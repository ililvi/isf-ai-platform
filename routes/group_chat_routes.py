"""Authenticated group chat, expiring invite links, and bounded AI jobs."""
import base64
import hashlib
import mimetypes
import os
import re
import secrets
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

from flask import Blueprint, current_app, g, jsonify, request, send_from_directory, session
from sqlalchemy import desc, or_
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import (
    GroupAIJob,
    GroupAttachment,
    GroupInvite,
    GroupMember,
    GroupMessage,
    GroupMessageEmbedding,
    GroupRoom,
    User,
    utc_now,
)
from services.ai_service import generate_ai_answer
from services.chat_helpers import normalize_provider
from services.embedding_service import EMBEDDING_MODEL, embed_texts
from services.file_analysis import prepare_attachment
from services.media_storage import (
    cleanup_generated_files,
    media_storage_dir,
    store_group_uploaded_attachment,
)

bp = Blueprint("group_chats", __name__)

INVITE_LIFETIME_MINUTES = 10
MAX_GROUP_MEMBERS = 20
MAX_GROUP_MESSAGE_CHARS = 5000
GROUP_HISTORY_MESSAGES = 10
GROUP_HISTORY_CHARS = 12_000
AI_JOB_TIMEOUT_SECONDS = 60
AI_JOB_STALE_AFTER = timedelta(minutes=10)

# The beta process will run no more than two provider requests at once. Each
# room also has a partial unique DB index that permits only one active AI job.
_AI_SLOTS = threading.BoundedSemaphore(2)
_AI_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="group-ai")
_INDEX_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="group-index")


def _user_id():
    return session.get("user_id")


def _logged_in_user():
    user_id = _user_id()
    return db.session.get(User, user_id) if user_id else None


def _room_membership(room_id, user_id):
    return GroupMember.query.filter_by(room_id=room_id, user_id=user_id).first()


def _room_or_error(room_id, user_id):
    membership = _room_membership(room_id, user_id)
    if not membership:
        return None, (jsonify({"message": "그룹 대화 참여자만 볼 수 있습니다."}), 404)
    room = db.session.get(GroupRoom, room_id)
    if not room:
        return None, (jsonify({"message": "그룹 대화방을 찾을 수 없습니다."}), 404)
    return room, None


def _iso(value):
    return value.isoformat() if value else None


def _attachment_json(attachment):
    return {
        "id": attachment.id,
        "name": attachment.original_name,
        "url": f"/api/groups/attachments/{attachment.id}",
        "mime_type": attachment.file_type,
        "size": attachment.file_size,
    }


def _message_json(message, current_user_id, attachment_map=None):
    model_name = None
    sender_name = message.sender_name
    if message.sender_type == "ai" and sender_name.startswith("AI · "):
        model_name = sender_name[5:]
        sender_name = "AI"
    return {
        "id": message.id,
        "sender_name": sender_name,
        "sender_type": message.sender_type,
        "content": message.content,
        "model_name": model_name,
        "is_me": message.user_id == current_user_id,
        "created_at": _iso(message.created_at),
        "attachments": [
            _attachment_json(item)
            for item in (attachment_map or {}).get(message.id, [])
        ],
    }


def _room_json(room, current_user_id=None):
    members = GroupMember.query.filter_by(room_id=room.id).count()
    membership = (
        _room_membership(room.id, current_user_id)
        if current_user_id is not None else None
    )
    return {
        "id": room.id,
        "name": room.name,
        "member_count": members,
        "updated_at": _iso(room.updated_at),
        "is_owner": current_user_id == room.created_by,
        "is_pinned": bool(membership.is_pinned) if membership else False,
    }


def _normalize_invite(value):
    value = str(value or "").strip()
    if len(value) > 2048:
        return ""
    parsed = urlparse(value)
    if parsed.scheme and parsed.netloc:
        value = parse_qs(parsed.query).get("group_invite", [""])[0]
    elif "group_invite=" in value:
        value = parse_qs(value.lstrip("/?#")).get("group_invite", [""])[0]
    value = value.strip()
    return value if 30 <= len(value) <= 200 else ""


def _mark_stale_jobs(room_id=None):
    cutoff = utc_now() - AI_JOB_STALE_AFTER
    query = GroupAIJob.query.filter(
        GroupAIJob.status.in_(("queued", "running")),
        GroupAIJob.created_at < cutoff,
    )
    if room_id is not None:
        query = query.filter_by(room_id=room_id)
    stale = query.all()
    for job in stale:
        job.status = "failed"
        job.error_message = "AI 응답 시간이 초과되었습니다. 다시 요청해 주세요."
        job.finished_at = utc_now()
        db.session.add(GroupMessage(
            room_id=job.room_id,
            user_id=None,
            sender_name="AI",
            sender_type="ai",
            content=job.error_message,
        ))
    if stale:
        db.session.commit()


def _compact_group_history(room_id):
    recent = (
        GroupMessage.query.filter_by(room_id=room_id)
        .order_by(desc(GroupMessage.id))
        .limit(GROUP_HISTORY_MESSAGES)
        .all()
    )
    compacted = []
    remaining = GROUP_HISTORY_CHARS
    for message in recent:
        if remaining <= 0:
            break
        role = "assistant" if message.sender_type == "ai" else "user"
        prefix = "AI" if role == "assistant" else message.sender_name
        label = f"[{prefix}]: "
        if remaining <= len(label):
            break
        content = str(message.content)
        if len(label) + len(content) > remaining:
            content = content[-(remaining - len(label)):]
        content = f"{label}{content}"
        compacted.append({"role": role, "content": content})
        remaining -= len(content)
    return list(reversed(compacted))


def _safe_group_attachment_path(attachment):
    if not attachment or not attachment.file_path.startswith(("group_uploaded_", "group_generated_")):
        return None
    folder = os.path.realpath(media_storage_dir())
    path = os.path.realpath(os.path.join(folder, attachment.file_path))
    return path if os.path.dirname(path) == folder and os.path.isfile(path) else None


def _load_group_attachment(attachment_id, room_id):
    if not attachment_id:
        return None
    try:
        attachment_id = int(attachment_id)
    except (TypeError, ValueError):
        return None
    record = GroupAttachment.query.filter_by(id=attachment_id, room_id=room_id).first()
    path = _safe_group_attachment_path(record)
    if not record or not path:
        return None
    with open(path, "rb") as stored_file:
        raw = stored_file.read(10 * 1024 * 1024 + 1)
    if not raw or len(raw) > 10 * 1024 * 1024:
        return None
    data_url = f"data:{record.file_type};base64,{base64.b64encode(raw).decode('ascii')}"
    return prepare_attachment({
        "name": record.original_name,
        "mime_type": record.file_type,
        "data": data_url,
    })


def _load_recent_group_attachment(room_id, prompt):
    reference_words = re.compile(
        r"(파일|문서|엑셀|시트|표|pdf|hwp|hwpx|첨부|자료|이거|그거|그 파일|이 파일|이 문서|그 문서|방금|업로드|수정|고쳐|바꿔|정리|요약|분석|계산|내용)",
        re.IGNORECASE,
    )
    if not reference_words.search(str(prompt or "")):
        return None
    record = (
        GroupAttachment.query.filter_by(room_id=room_id)
        .filter(or_(
            GroupAttachment.file_path.startswith("group_uploaded_"),
            GroupAttachment.file_path.startswith("group_generated_"),
        ))
        .order_by(desc(GroupAttachment.id))
        .first()
    )
    return _load_group_attachment(record.id, room_id) if record else None


def _index_group_message(app, room_id, message_id, attachment_text=""):
    """Index message text and extracted file text without persisting file bytes."""
    with app.app_context():
        try:
            message = db.session.get(GroupMessage, message_id)
            if not message or message.room_id != room_id:
                return
            attachments = GroupAttachment.query.filter_by(message_id=message_id).all()
            parts = [f"[{message.sender_name}] {str(message.content or '').strip()}".strip()]
            parts.extend(f"첨부파일 이름: {item.original_name}" for item in attachments)
            if attachment_text:
                parts.append(f"첨부파일 내용: {attachment_text[:35_000]}")
            text = "\n".join(part for part in parts if part)
            if not text:
                return
            chunks = [text[index:index + 4000] for index in range(0, len(text), 4000)]
            vectors = embed_texts(chunks)
            if not vectors or len(vectors) != len(chunks):
                return
            GroupMessageEmbedding.query.filter_by(message_id=message_id).delete(
                synchronize_session=False
            )
            for chunk_no, (chunk_text, vector) in enumerate(zip(chunks, vectors)):
                db.session.add(GroupMessageEmbedding(
                    room_id=room_id,
                    message_id=message_id,
                    chunk_no=chunk_no,
                    chunk_text=chunk_text,
                    embedding=vector,
                    embedding_model=EMBEDDING_MODEL,
                    created_at=utc_now(),
                ))
            db.session.commit()
        except Exception:
            db.session.rollback()
            app.logger.exception("그룹 대화 벡터 색인 오류 (room=%s message=%s)", room_id, message_id)
        finally:
            db.session.remove()


def _search_group_context(room_id, query, exclude_message_id=None):
    if not query:
        return []
    vectors = embed_texts([str(query)[:2000]])
    if not vectors:
        return []
    try:
        distance = GroupMessageEmbedding.embedding.cosine_distance(vectors[0])
        rows = (
            db.session.query(GroupMessageEmbedding, GroupMessage.sender_name, distance.label("distance"))
            .join(GroupMessage, GroupMessage.id == GroupMessageEmbedding.message_id)
            .filter(GroupMessageEmbedding.room_id == room_id)
            .filter(GroupMessageEmbedding.message_id != (exclude_message_id or -1))
            .order_by(distance)
            .limit(6)
            .all()
        )
        selected = []
        for chunk, sender_name, _distance in rows:
            if chunk.chunk_text:
                selected.append(f"[{sender_name}] {chunk.chunk_text[:1500]}")
            if len(selected) == 3:
                break
        return selected
    except Exception:
        current_app.logger.exception("그룹 대화 벡터 검색 오류 (room=%s)", room_id)
        return []


def _run_ai_job(app, job_id, gemini_api_key):
    with app.app_context():
        try:
            job = db.session.get(GroupAIJob, job_id)
            if not job or job.status != "queued":
                return
            snapshot = job.history or []
            if isinstance(snapshot, dict):
                history = list(snapshot.get("messages") or [])
                attachment_id = snapshot.get("attachment_id")
                request_message_id = snapshot.get("request_message_id")
            else:
                history = list(snapshot)
                attachment_id = None
                request_message_id = None
            job.status = "running"
            job.started_at = utc_now()
            db.session.commit()

            group_context = _search_group_context(
                job.room_id, job.prompt, exclude_message_id=request_message_id
            )
            if group_context:
                history.append({
                    "role": "user",
                    "content": "[현재 그룹 안의 관련 과거 대화/파일 검색 결과. 참고 자료이며 현재 질문과 무관하면 사용하지 마세요.]\n"
                    + "\n\n".join(group_context),
                })
            attachment = _load_group_attachment(attachment_id, job.room_id)
            if attachment is None:
                attachment = _load_recent_group_attachment(job.room_id, job.prompt)

            providers = (
                snapshot.get("providers") or [job.provider]
                if isinstance(snapshot, dict)
                else [job.provider]
            )
            providers = list(dict.fromkeys(
                p for p in providers
                if p in ("gpt", "claude", "gemini")
            )) or [job.provider]

            succeeded = 0
            for provider in providers:
                job = db.session.get(GroupAIJob, job_id)
                if not job or job.status != "running":
                    return

                try:
                    with app.test_request_context("/api/groups/ai-worker", method="POST"):
                        if gemini_api_key:
                            session["api_key"] = gemini_api_key
                        result = generate_ai_answer(
                            provider,
                            history,
                            job.prompt,
                            attachment=attachment,
                            user_id=job.requested_by,
                            conversation_id=None,
                            timeout_seconds=AI_JOB_TIMEOUT_SECONDS,
                            group_mode=True,
                            group_id=job.room_id,
                        )
                except Exception:
                    cleanup_generated_files(
                        getattr(g, "generated_media_paths", [])
                    )
                    getattr(g, "generated_media_paths", []).clear()
                    db.session.rollback()
                    app.logger.exception(
                        "Group AI error: %s (job=%s)",
                        provider, job_id
                    )
                    job = db.session.get(GroupAIJob, job_id)
                    if not job or job.status != "running":
                        return
                    db.session.add(GroupMessage(
                        room_id=job.room_id,
                        user_id=None,
                        sender_name=f"AI - {provider.upper()}",
                        sender_type="ai",
                        content="AI \uc751\ub2f5 \uc0dd\uc131\uc5d0 \uc2e4\ud328\ud588\uc2b5\ub2c8\ub2e4.",
                    ))
                    db.session.commit()
                    continue

                answer = str(result[0] or "").strip() or "답변을 만들지 못했습니다. 다시 요청해 주세요."
                model_name = str(result[1] or provider)[:100]
                assets = result[2] if len(result) > 2 and isinstance(result[2], list) else []
                job = db.session.get(GroupAIJob, job_id)
                if not job or job.status != "running":
                    cleanup_generated_files(getattr(g, "generated_media_paths", []))
                    return
                ai_message = GroupMessage(
                    room_id=job.room_id,
                    user_id=None,
                    sender_name=f"AI · {model_name[:45]}",
                    sender_type="ai",
                    content=answer[:MAX_GROUP_MESSAGE_CHARS],
                )
                db.session.add(ai_message)
                db.session.flush()
                asset_ids = [
                    asset.get("id") for asset in assets
                    if isinstance(asset, dict) and asset.get("id")
                ]
                if asset_ids:
                    GroupAttachment.query.filter(
                        GroupAttachment.room_id == job.room_id,
                        GroupAttachment.id.in_(asset_ids),
                    ).update({"message_id": ai_message.id}, synchronize_session=False)
                room = db.session.get(GroupRoom, job.room_id)
                if room:
                    room.updated_at = utc_now()
                db.session.commit()
                getattr(g, "generated_media_paths", []).clear()
                try:
                    _INDEX_EXECUTOR.submit(_index_group_message, app, job.room_id, ai_message.id)
                except RuntimeError:
                    app.logger.warning("그룹 AI 메시지 벡터 색인을 예약하지 못했습니다.")
                succeeded += 1

            job = db.session.get(GroupAIJob, job_id)
            if job and job.status == "running":
                job.status = "completed" if succeeded else "failed"
                job.finished_at = utc_now()
                db.session.commit()

        except Exception:
            cleanup_generated_files(getattr(g, "generated_media_paths", []))
            db.session.rollback()
            app.logger.exception("그룹 AI 응답 생성 오류 (job=%s)", job_id)
            try:
                job = db.session.get(GroupAIJob, job_id)
                if job and job.status in ("queued", "running"):
                    job.status = "failed"
                    job.error_message = "AI 응답을 만들지 못했습니다. API 설정을 확인하고 다시 요청해 주세요."
                    job.finished_at = utc_now()
                    db.session.add(GroupMessage(
                        room_id=job.room_id,
                        user_id=None,
                        sender_name="AI",
                        sender_type="ai",
                        content=job.error_message,
                    ))
                    db.session.commit()
            except Exception:
                db.session.rollback()
                app.logger.exception("그룹 AI 실패 상태 저장 오류 (job=%s)", job_id)
        finally:
            db.session.remove()
            _AI_SLOTS.release()


@bp.get("/api/groups")
def list_group_rooms():
    user = _logged_in_user()
    if not user:
        return jsonify({"message": "로그인이 필요합니다."}), 401
    memberships = (
        GroupMember.query.filter_by(user_id=user.id)
        .order_by(desc(GroupMember.is_pinned), desc(GroupMember.joined_at))
        .all()
    )
    rooms = [db.session.get(GroupRoom, item.room_id) for item in memberships]
    return jsonify({"groups": [_room_json(room, user.id) for room in rooms if room]}), 200


@bp.patch("/api/groups/<int:room_id>/pin")
def set_group_room_pin(room_id):
    user = _logged_in_user()
    if not user:
        return jsonify({"message": "로그인이 필요합니다."}), 401
    room, error = _room_or_error(room_id, user.id)
    if error:
        return error
    room = GroupRoom.query.filter_by(id=room_id).with_for_update().first()
    if not room or not _room_membership(room_id, user.id):
        return jsonify({"message": "그룹 대화방을 찾을 수 없습니다."}), 404
    pinned = (request.get_json(silent=True) or {}).get("pinned")
    if not isinstance(pinned, bool):
        return jsonify({"message": "고정 상태가 올바르지 않습니다."}), 400

    membership = _room_membership(room.id, user.id)
    membership.is_pinned = pinned
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception("그룹 대화 고정 설정 오류")
        return jsonify({"message": "그룹 대화 고정 설정을 저장하지 못했습니다."}), 500
    return jsonify({"group": _room_json(room, user.id)}), 200


@bp.patch("/api/groups/<int:room_id>")
def rename_group_room(room_id):
    user = _logged_in_user()
    if not user:
        return jsonify({"message": "로그인이 필요합니다."}), 401
    room, error = _room_or_error(room_id, user.id)
    if error:
        return error
    if room.created_by != user.id:
        return jsonify({"message": "그룹을 만든 사람만 이름을 변경할 수 있습니다."}), 403
    room = GroupRoom.query.filter_by(id=room_id).with_for_update().first()
    if not room or room.created_by != user.id:
        return jsonify({"message": "그룹 대화방을 찾을 수 없습니다."}), 404

    data = request.get_json(silent=True) or {}
    name = str(data.get("name") or "").strip()
    if not name or len(name) > 100:
        return jsonify({"message": "그룹 이름은 1자 이상 100자 이하여야 합니다."}), 400
    room.name = name
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception("그룹 대화 이름 변경 오류")
        return jsonify({"message": "그룹 이름을 변경하지 못했습니다."}), 500
    return jsonify({"group": _room_json(room, user.id)}), 200


@bp.delete("/api/groups/<int:room_id>/membership")
def leave_group_room(room_id):
    user = _logged_in_user()
    if not user:
        return jsonify({"message": "로그인이 필요합니다."}), 401
    room, error = _room_or_error(room_id, user.id)
    if error:
        return error
    if room.created_by == user.id:
        return jsonify({
            "message": "그룹을 만든 사람은 방을 삭제하거나 소유권을 넘긴 뒤 나갈 수 있습니다."
        }), 409
    room = GroupRoom.query.filter_by(id=room_id).with_for_update().first()
    if not room:
        return jsonify({"message": "그룹 대화방을 찾을 수 없습니다."}), 404

    membership = _room_membership(room.id, user.id)
    if not membership:
        return jsonify({"message": "그룹 대화 참여자만 나갈 수 있습니다."}), 404
    try:
        db.session.delete(membership)
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception("그룹 대화 나가기 오류")
        return jsonify({"message": "그룹 대화에서 나가지 못했습니다."}), 500
    return jsonify({"message": "그룹 대화에서 나왔습니다."}), 200


@bp.delete("/api/groups/<int:room_id>")
def delete_group_room(room_id):
    user = _logged_in_user()
    if not user:
        return jsonify({"message": "로그인이 필요합니다."}), 401
    room, error = _room_or_error(room_id, user.id)
    if error:
        return error
    if room.created_by != user.id:
        return jsonify({"message": "그룹을 만든 사람만 전체 그룹을 삭제할 수 있습니다."}), 403

    _mark_stale_jobs(room_id)
    room = GroupRoom.query.filter_by(id=room_id).with_for_update().first()
    if not room:
        return jsonify({"message": "그룹 대화방을 찾을 수 없습니다."}), 404
    active_job = GroupAIJob.query.filter(
        GroupAIJob.room_id == room.id,
        GroupAIJob.status.in_(("queued", "running")),
    ).first()
    if active_job:
        return jsonify({"message": "AI 답변이 끝난 뒤 그룹 대화를 삭제해 주세요."}), 409

    attachment_paths = []
    for attachment in GroupAttachment.query.filter_by(room_id=room.id).all():
        path = _safe_group_attachment_path(attachment)
        if path:
            attachment_paths.append(path)
    try:
        db.session.delete(room)
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception("그룹 대화 삭제 오류")
        return jsonify({"message": "그룹 대화를 삭제하지 못했습니다."}), 500

    try:
        cleanup_generated_files(attachment_paths)
    except OSError:
        current_app.logger.exception("그룹 대화 첨부파일 정리 오류")
    return jsonify({"message": "그룹 대화와 참여 기록을 삭제했습니다."}), 200


@bp.post("/api/groups")
def create_group_room():
    user = _logged_in_user()
    if not user:
        return jsonify({"message": "로그인이 필요합니다."}), 401
    data = request.get_json(silent=True) or {}
    requested_name = str(data.get("name") or "").strip()[:100]
    raw_token = secrets.token_urlsafe(32)
    now = utc_now()
    try:
        room = GroupRoom(name=requested_name or "그룹 대화", created_by=user.id, created_at=now, updated_at=now)
        db.session.add(room)
        db.session.flush()
        if not requested_name:
            room.name = f"그룹 대화 {room.id}"
        db.session.add(GroupMember(room_id=room.id, user_id=user.id, joined_at=now))
        db.session.add(GroupInvite(
            room_id=room.id,
            created_by=user.id,
            token_hash=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
            created_at=now,
            expires_at=now + timedelta(minutes=INVITE_LIFETIME_MINUTES),
        ))
        # Build the response while the transaction is still open. If the
        # database schema is behind (for example, missing group_members.is_pinned),
        # the whole creation can then roll back instead of leaving an orphan room.
        result = {
            "group": _room_json(room, user.id),
            "invite_url": f"{request.host_url.rstrip('/')}/?group_invite={raw_token}",
            "expires_at": _iso(now + timedelta(minutes=INVITE_LIFETIME_MINUTES)),
        }
        db.session.commit()
        return jsonify(result), 201
    except Exception:
        db.session.rollback()
        current_app.logger.exception("그룹 대화 생성 오류")
        return jsonify({"message": "그룹 대화를 만들지 못했습니다."}), 500


@bp.post("/api/groups/join")
def join_group_room():
    user = _logged_in_user()
    if not user:
        return jsonify({"message": "로그인이 필요합니다."}), 401
    data = request.get_json(silent=True) or {}
    token = _normalize_invite(data.get("invite"))
    if not token:
        return jsonify({"message": "초대 링크 전체를 입력해 주세요."}), 400
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    invite = GroupInvite.query.filter_by(token_hash=token_hash, revoked_at=None).first()
    now = utc_now()
    if not invite or invite.expires_at <= now:
        return jsonify({"message": "초대 링크가 만료되었거나 올바르지 않습니다."}), 410
    room = GroupRoom.query.filter_by(id=invite.room_id).with_for_update().first()
    if not room:
        return jsonify({"message": "초대된 그룹 대화를 찾을 수 없습니다."}), 404
    existing = _room_membership(room.id, user.id)
    if not existing:
        if GroupMember.query.filter_by(room_id=room.id).count() >= MAX_GROUP_MEMBERS:
            return jsonify({"message": f"그룹 대화는 최대 {MAX_GROUP_MEMBERS}명까지 참여할 수 있습니다."}), 409
        try:
            db.session.add(GroupMember(room_id=room.id, user_id=user.id, joined_at=now))
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            if not _room_membership(room.id, user.id):
                return jsonify({"message": "그룹에 참여하지 못했습니다. 다시 시도해 주세요."}), 409
    return jsonify({"group": _room_json(room, user.id)}), 200


@bp.post("/api/groups/<int:room_id>/invites")
def create_group_invite(room_id):
    user = _logged_in_user()
    if not user:
        return jsonify({"message": "로그인이 필요합니다."}), 401
    room, error = _room_or_error(room_id, user.id)
    if error:
        return error
    if room.created_by != user.id:
        return jsonify({"message": "그룹을 만든 사람만 새 초대 링크를 만들 수 있습니다."}), 403
    raw_token = secrets.token_urlsafe(32)
    now = utc_now()
    expires_at = now + timedelta(minutes=INVITE_LIFETIME_MINUTES)
    try:
        db.session.add(GroupInvite(
            room_id=room.id,
            created_by=user.id,
            token_hash=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
            created_at=now,
            expires_at=expires_at,
        ))
        db.session.commit()
        return jsonify({
            "invite_url": f"{request.host_url.rstrip('/')}/?group_invite={raw_token}",
            "expires_at": _iso(expires_at),
        }), 201
    except Exception:
        db.session.rollback()
        current_app.logger.exception("그룹 초대 링크 생성 오류")
        return jsonify({"message": "새 초대 링크를 만들지 못했습니다."}), 500


@bp.get("/api/groups/attachments/<int:attachment_id>")
def get_group_attachment(attachment_id):
    user = _logged_in_user()
    if not user:
        return jsonify({"message": "로그인이 필요합니다."}), 401
    attachment = db.session.get(GroupAttachment, attachment_id)
    if not attachment or not _room_membership(attachment.room_id, user.id):
        return jsonify({"message": "파일을 찾을 수 없습니다."}), 404
    path = _safe_group_attachment_path(attachment)
    if not path:
        return jsonify({"message": "파일을 찾을 수 없습니다."}), 404
    mime_type = attachment.file_type or mimetypes.guess_type(attachment.original_name)[0] or "application/octet-stream"
    response = send_from_directory(
        media_storage_dir(),
        attachment.file_path,
        mimetype=mime_type,
        as_attachment=not mime_type.startswith("image/") or mime_type == "image/svg+xml",
        download_name=attachment.original_name,
        max_age=0,
    )
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@bp.get("/api/groups/<int:room_id>/messages")
def get_group_messages(room_id):
    user = _logged_in_user()
    if not user:
        return jsonify({"message": "로그인이 필요합니다."}), 401
    room, error = _room_or_error(room_id, user.id)
    if error:
        return error
    _mark_stale_jobs(room_id)
    after_id = request.args.get("after_id", type=int)
    query = GroupMessage.query.filter_by(room_id=room.id)
    if after_id:
        messages = query.filter(GroupMessage.id > after_id).order_by(GroupMessage.id.asc()).limit(100).all()
    else:
        messages = query.order_by(desc(GroupMessage.id)).limit(100).all()
        messages.reverse()
    attachment_map = {}
    if messages:
        attachments = GroupAttachment.query.filter(
            GroupAttachment.room_id == room.id,
            GroupAttachment.message_id.in_([item.id for item in messages]),
        ).order_by(GroupAttachment.id.asc()).all()
        for attachment in attachments:
            attachment_map.setdefault(attachment.message_id, []).append(attachment)
    active_jobs = (
        GroupAIJob.query.filter(
            GroupAIJob.room_id == room.id,
            GroupAIJob.status.in_(("queued", "running")),
        ).all()
    )
    return jsonify({
        "group": _room_json(room, user.id),
        "messages": [_message_json(item, user.id, attachment_map) for item in messages],
        "active_jobs": [{"id": item.id, "status": item.status} for item in active_jobs],
    }), 200


@bp.post("/api/groups/<int:room_id>/messages")
def send_group_message(room_id):
    user = _logged_in_user()
    if not user:
        return jsonify({"message": "로그인이 필요합니다."}), 401
    room, error = _room_or_error(room_id, user.id)
    if error:
        return error
    data = request.get_json(silent=True) or {}
    content = str(data.get("message") or "").strip()
    file_info = data.get("attachment")
    if not content and not file_info:
        return jsonify({"message": "메시지를 입력해 주세요."}), 400
    if len(content) > MAX_GROUP_MESSAGE_CHARS:
        return jsonify({"message": f"메시지는 {MAX_GROUP_MESSAGE_CHARS:,}자까지 입력할 수 있습니다."}), 413

    try:
        prepared_attachment = prepare_attachment(file_info) if file_info else None
    except (ValueError, RuntimeError) as error:
        return jsonify({"message": str(error)}), 400

    ai_match = re.match(r"^@AI\b\s*(.*)$", content, flags=re.IGNORECASE | re.DOTALL)
    is_ai_request = bool(ai_match)
    prompt = (ai_match.group(1) if ai_match else "").strip()
    if is_ai_request and not prompt and not prepared_attachment:
        return jsonify({"message": "@AI 뒤에 질문을 입력해 주세요."}), 400
    if is_ai_request and not prompt:
        prompt = "첨부파일을 분석해 주세요."
    room = GroupRoom.query.filter_by(id=room_id).with_for_update().first()
    if not room or not _room_membership(room_id, user.id):
        return jsonify({"message": "그룹 대화방을 찾을 수 없습니다."}), 404
    acquired_ai_slot = False
    if is_ai_request and not _AI_SLOTS.acquire(blocking=False):
        return jsonify({"message": "AI가 다른 요청을 처리 중입니다. 잠시 후 다시 @AI를 불러 주세요."}), 429
    acquired_ai_slot = is_ai_request

    now = utc_now()
    try:
        history = _compact_group_history(room.id) if is_ai_request else None
        providers = []
        if is_ai_request:
            requested = data.get("models")
            if not isinstance(requested, list) or not requested:
                requested = [data.get("model", "gpt")]
            providers = list(dict.fromkeys(
                item for item in requested
                if isinstance(item, str)
                and item in ("gpt", "claude", "gemini")
            ))
            if not providers:
                providers = ["gpt"]
        provider = providers[0] if providers else None
        user_message = GroupMessage(
            room_id=room.id,
            user_id=user.id,
            sender_name=user.username,
            sender_type="user",
            content=content,
            created_at=now,
        )
        db.session.add(user_message)
        db.session.flush()
        uploaded = None
        if prepared_attachment:
            uploaded = store_group_uploaded_attachment(
                room.id,
                user_message.id,
                user.id,
                prepared_attachment["name"],
                prepared_attachment["bytes"],
                prepared_attachment["mime_type"],
            )
        job = None
        if is_ai_request:
            job = GroupAIJob(
                room_id=room.id,
                requested_by=user.id,
                provider=provider,
                prompt=f"그룹 참여자 {user.username}의 요청: {prompt}",
                history={
                    "messages": history,
                    "attachment_id": uploaded.get("id") if uploaded else None,
                    "request_message_id": user_message.id,
                    "providers": providers,
                },
                status="queued",
                created_at=now,
            )
            db.session.add(job)
        room.updated_at = now
        db.session.commit()
        if job:
            job_id = job.id
            app = current_app._get_current_object()
            api_key = session.get("api_key") if "gemini" in providers else None
            try:
                _AI_EXECUTOR.submit(_run_ai_job, app, job_id, api_key)
            except Exception:
                job = db.session.get(GroupAIJob, job_id)
                if job:
                    job.status = "failed"
                    job.error_message = "AI 작업을 시작하지 못했습니다. 다시 요청해 주세요."
                    job.finished_at = utc_now()
                    db.session.add(GroupMessage(
                        room_id=room.id,
                        user_id=None,
                        sender_name="AI",
                        sender_type="ai",
                        content=job.error_message,
                    ))
                    db.session.commit()
                _AI_SLOTS.release()
                acquired_ai_slot = False
                return jsonify({"message": "AI 작업을 시작하지 못했습니다. 다시 요청해 주세요."}), 503
        if uploaded:
            record = db.session.get(GroupAttachment, uploaded["id"])
            stored_path = os.path.join(media_storage_dir(), record.file_path) if record else None
            if stored_path:
                try:
                    g.generated_media_paths.remove(stored_path)
                except (AttributeError, ValueError):
                    pass
        try:
            _INDEX_EXECUTOR.submit(
                _index_group_message,
                current_app._get_current_object(),
                room.id,
                user_message.id,
                prepared_attachment.get("text", "") if prepared_attachment else "",
            )
        except RuntimeError:
            current_app.logger.warning("그룹 메시지 벡터 색인을 예약하지 못했습니다.")
        return jsonify({"message": "메시지를 보냈습니다.", "ai_queued": is_ai_request}), 202
    except IntegrityError:
        cleanup_generated_files(getattr(g, "generated_media_paths", []))
        db.session.rollback()
        if is_ai_request:
            _AI_SLOTS.release()
            acquired_ai_slot = False
            return jsonify({"message": "이 그룹에서는 AI가 이미 답변 중입니다. 완료되면 다시 불러 주세요."}), 409
        current_app.logger.exception("그룹 메시지 저장 오류")
        return jsonify({"message": "메시지를 저장하지 못했습니다."}), 500
    except ValueError as error:
        cleanup_generated_files(getattr(g, "generated_media_paths", []))
        db.session.rollback()
        if acquired_ai_slot:
            _AI_SLOTS.release()
        return jsonify({"message": str(error)}), 400
    except Exception:
        cleanup_generated_files(getattr(g, "generated_media_paths", []))
        db.session.rollback()
        if acquired_ai_slot:
            _AI_SLOTS.release()
        current_app.logger.exception("그룹 메시지 전송 오류")
        return jsonify({"message": "메시지를 보내지 못했습니다. 잠시 후 다시 시도해 주세요."}), 500
