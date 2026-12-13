from datetime import timezone
import mimetypes
import os
from types import SimpleNamespace

from flask import Blueprint, current_app, jsonify, render_template, request, send_from_directory
from sqlalchemy import String, Text, cast, desc, func, literal, or_

from extensions import db
from models import (
    Conversation,
    ConversationDocument,
    ConversationEmbedding,
    GroupAttachment,
    GroupMember,
    GroupMessage,
    GroupMessageEmbedding,
    GroupRoom,
    User,
)
from services.admin_auth import admin_api_required, admin_page_required
from services.embedding_service import EMBEDDING_MODEL, embed_texts
from services.media_storage import media_storage_dir

bp = Blueprint("admin", __name__)


def _iso(value):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _provider_values(messages):
    """Return providers actually recorded on messages, with model-name fallback."""
    providers = set()
    for message in messages:
        if not isinstance(message, dict):
            continue
        value = str(message.get("provider") or message.get("model") or "").strip().lower()
        if not value:
            continue
        if "gpt" in value or "openai" in value:
            providers.add("gpt")
        elif "claude" in value or "anthropic" in value:
            providers.add("claude")
        elif "gemini" in value or "google" in value:
            providers.add("gemini")
    return sorted(providers)


def _valid_messages(document):
    if not document or not isinstance(document.content, dict):
        return []
    messages = document.content.get("messages", [])
    if not isinstance(messages, list):
        return []
    return [
        message for message in messages
        if isinstance(message, dict) and message.get("role") in {"user", "assistant"}
    ]


def _provider_usage(messages):
    """Count assistant responses by the provider recorded on each message."""
    counts = {}
    for message in messages:
        if not isinstance(message, dict) or message.get("role") != "assistant":
            continue
        value = str(message.get("provider") or message.get("model") or "").strip().lower()
        if not value:
            continue
        if "gpt" in value or "openai" in value:
            key = "gpt"
        elif "claude" in value or "anthropic" in value:
            key = "claude"
        elif "gemini" in value or "google" in value:
            key = "gemini"
        else:
            key = value
        counts[key] = counts.get(key, 0) + 1
    return counts


def _message_preview(messages):
    for message in reversed(messages):
        if not isinstance(message, dict):
            continue
        content = message.get("content")
        if isinstance(content, str) and content.strip():
            return " ".join(content.split())[:150]
    return "메시지가 없습니다."


@bp.get("/admin")
@admin_page_required
def admin_page(admin):
    return render_template("admin.html", admin_name=admin.username)


@bp.get("/api/admin/users")
@admin_api_required
def list_users():
    search = (request.args.get("q") or "").strip()[:120]

    query = (
        db.session.query(
            User,
            func.count(Conversation.id).label("conversation_count"),
            func.max(Conversation.updated_at).label("last_activity"),
        )
        .outerjoin(Conversation, Conversation.user_id == User.id)
        .group_by(User.id)
        .order_by(func.max(Conversation.updated_at).desc().nullslast(), desc(User.created_at), desc(User.id))
    )

    if search:
        pattern = f"%{search}%"
        query = query.filter(
            or_(User.username.ilike(pattern), User.email.ilike(pattern))
        )

    # 관리자 계정 자체는 일반 사용자 모니터링 목록에서 제외합니다.
    rows = query.filter(User.is_admin.is_(False)).limit(200).all()
    user_ids = [user.id for user, _count, _activity in rows]
    stats = {
        user_id: {"message_count": 0, "provider_usage": {}}
        for user_id in user_ids
    }

    if user_ids:
        documents = (
            db.session.query(Conversation.user_id, ConversationDocument.content)
            .join(
                ConversationDocument,
                ConversationDocument.conversation_id == Conversation.id,
            )
            .filter(Conversation.user_id.in_(user_ids))
            .all()
        )
        for user_id, content in documents:
            messages = []
            if isinstance(content, dict):
                raw_messages = content.get("messages", [])
                if isinstance(raw_messages, list):
                    messages = [
                        item for item in raw_messages
                        if isinstance(item, dict)
                        and item.get("role") in {"user", "assistant"}
                    ]
            stats[user_id]["message_count"] += len(messages)
            for provider, count in _provider_usage(messages).items():
                usage = stats[user_id]["provider_usage"]
                usage[provider] = usage.get(provider, 0) + count

    return jsonify({
        "users": [{
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "created_at": _iso(user.created_at),
            "conversation_count": int(conversation_count or 0),
            "message_count": stats[user.id]["message_count"],
            "provider_usage": stats[user.id]["provider_usage"],
            "providers": sorted(stats[user.id]["provider_usage"].keys()),
            "last_activity": _iso(last_activity),
        } for user, conversation_count, last_activity in rows]
    }), 200


@bp.get("/api/admin/users/<int:user_id>/conversations")
@admin_api_required
def list_user_conversations(user_id):
    user = db.session.get(User, user_id)
    if not user:
        return jsonify({"message": "사용자를 찾을 수 없습니다."}), 404

    search = (request.args.get("q") or "").strip()[:160].lower()
    provider_filter = (request.args.get("provider") or "all").strip().lower()
    sort_order = (request.args.get("sort") or "newest").strip().lower()

    query = Conversation.query.filter_by(user_id=user_id)
    if search:
        query = query.filter(Conversation.title.ilike(f"%{search}%"))
    if sort_order == "oldest":
        query = query.order_by(Conversation.updated_at.asc(), Conversation.id.asc())
    else:
        query = query.order_by(Conversation.updated_at.desc(), Conversation.id.desc())

    conversations = query.limit(250).all()
    conversation_ids = [item.id for item in conversations]
    documents = {}
    if conversation_ids:
        documents = {
            item.conversation_id: item
            for item in ConversationDocument.query.filter(
                ConversationDocument.conversation_id.in_(conversation_ids)
            ).all()
        }

    results = []
    for conversation in conversations:
        document = documents.get(conversation.id)
        messages = _valid_messages(document)
        providers = _provider_values(messages)
        if provider_filter in {"gpt", "claude", "gemini"} and provider_filter not in providers:
            continue
        results.append({
            "id": conversation.id,
            "title": conversation.title,
            "created_at": _iso(conversation.created_at),
            "updated_at": _iso(conversation.updated_at),
            "message_count": len(messages),
            "providers": providers,
            "provider_usage": _provider_usage(messages),
            "preview": _message_preview(messages),
        })

    return jsonify({
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
        },
        "conversations": results,
    }), 200


@bp.get("/api/admin/conversations/<int:conversation_id>")
@admin_api_required
def get_conversation_detail(conversation_id):
    conversation = db.session.get(Conversation, conversation_id)
    if not conversation:
        return jsonify({"message": "대화를 찾을 수 없습니다."}), 404

    document = db.session.get(ConversationDocument, conversation.id)
    messages = _valid_messages(document)

    return jsonify({
        "conversation": {
            "id": conversation.id,
            "title": conversation.title,
            "created_at": _iso(conversation.created_at),
            "updated_at": _iso(conversation.updated_at),
            "message_count": len(messages),
            "providers": _provider_values(messages),
            "provider_usage": _provider_usage(messages),
        },
        "user": {
            "id": conversation.user.id,
            "username": conversation.user.username,
            "email": conversation.user.email,
            "created_at": _iso(conversation.user.created_at),
        },
        "messages": messages,
    }), 200


def _admin_search_excerpt(value, query, limit=260):
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    position = text.casefold().find(query.casefold())
    start = max(0, position - limit // 3) if position >= 0 else 0
    end = min(len(text), start + limit)
    excerpt = text[start:end]
    return ("…" if start else "") + excerpt + ("…" if end < len(text) else "")


def _merge_admin_search_rows(results, rows, kind, source, query):
    """Merge ranked keyword/vector candidates with reciprocal-rank fusion."""
    seen = set()
    rank = 0
    for row in rows:
        entity_id = row.conversation_id if kind == "direct" else row.message_id
        key = (kind, int(entity_id))
        if key in seen:
            continue
        seen.add(key)
        rank += 1

        hit = results.get(key)
        if hit is None:
            hit = {
                "kind": kind,
                "conversation_id": int(row.conversation_id) if kind == "direct" else None,
                "group_id": int(row.group_id) if kind == "group" else None,
                "message_id": int(row.message_id) if kind == "group" else None,
                "title": row.title or ("새 대화" if kind == "direct" else f"그룹 대화 {row.group_id}"),
                "username": row.username if kind == "direct" else None,
                "email": row.email if kind == "direct" else None,
                "sender_name": row.sender_name if kind == "group" else None,
                "created_at": row.updated_at if kind == "direct" else row.created_at,
                "match_text": _admin_search_excerpt(row.match_text, query),
                "match_context": str(row.match_text or ""),
                "similarity": None,
                "_sources": set(),
                "_rank_score": 0.0,
            }
            results[key] = hit

        hit["_rank_score"] += 1.0 / (60 + rank)
        hit["_sources"].add(source)
        if source == "keyword":
            # Prefer the exact lexical hit for the preview when both methods
            # find the same conversation or group message.
            hit["match_text"] = _admin_search_excerpt(row.match_text, query)
            hit["match_context"] = str(row.match_text or "")
        elif row.distance is not None:
            similarity = 1.0 - float(row.distance)
            if hit["similarity"] is None or similarity > hit["similarity"]:
                hit["similarity"] = similarity
                if "keyword" not in hit["_sources"]:
                    hit["match_text"] = _admin_search_excerpt(row.match_text, query)
                    hit["match_context"] = str(row.match_text or "")


def _message_text_for_keyword_search(message):
    content = message.get("content")
    text = content if isinstance(content, str) else str(content or "")
    attachment_text = str(message.get("attachment_text") or "").strip()
    if attachment_text:
        text = f"{text}\n첨부파일 내용: {attachment_text}"
    return text.strip()


@bp.get("/api/admin/search/messages")
@admin_api_required
def search_admin_messages():
    query_text = (request.args.get("q") or "").strip()[:2000]
    scope = (request.args.get("scope") or "all").strip().lower()
    if scope not in {"all", "direct", "groups"}:
        scope = "all"
    if len(query_text) < 2:
        return jsonify({"message": "검색어를 두 글자 이상 입력해 주세요."}), 400

    # Escape LIKE metacharacters so the user's input is treated literally.
    escaped_query = query_text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped_query}%"
    vectors = None
    try:
        vectors = embed_texts([query_text])
    except Exception:
        current_app.logger.exception("관리자 메시지 검색 임베딩 생성 오류")

    candidates = {}
    candidate_limit = 50
    semantic_query_count = 0
    semantic_query_failed = False

    if scope in {"all", "direct"}:
        direct_base = (
            db.session.query(
                Conversation.id.label("conversation_id"),
                Conversation.title.label("title"),
                Conversation.updated_at.label("updated_at"),
                User.username.label("username"),
                User.email.label("email"),
                ConversationEmbedding.chunk_text.label("match_text"),
                ConversationEmbedding.id.label("embedding_id"),
            )
            .select_from(ConversationEmbedding)
            .join(Conversation, Conversation.id == ConversationEmbedding.conversation_id)
            .join(User, User.id == Conversation.user_id)
            .join(ConversationDocument, ConversationDocument.conversation_id == Conversation.id)
            .filter(
                ConversationEmbedding.embedding_model == EMBEDDING_MODEL,
                ConversationEmbedding.source_version == ConversationDocument.version,
            )
        )

        if vectors:
            try:
                distance = ConversationEmbedding.embedding.cosine_distance(vectors[0])
                semantic_rows = (
                    direct_base.add_columns(distance.label("distance"))
                    .filter(distance <= 0.65)
                    .order_by(distance)
                    .limit(candidate_limit)
                    .all()
                )
                _merge_admin_search_rows(candidates, semantic_rows, "direct", "semantic", query_text)
                semantic_query_count += 1
            except Exception:
                db.session.rollback()
                semantic_query_failed = True
                current_app.logger.exception("관리자 1:1 메시지 벡터 검색 오류")

        keyword_rows = (
            direct_base.add_columns(literal(None).label("distance"))
            .filter(ConversationEmbedding.chunk_text.ilike(pattern, escape="\\"))
            .order_by(
                func.strpos(func.lower(ConversationEmbedding.chunk_text), query_text.lower()),
                Conversation.updated_at.desc(),
                ConversationEmbedding.chunk_no.asc(),
            )
            .limit(candidate_limit)
            .all()
        )
        _merge_admin_search_rows(candidates, keyword_rows, "direct", "keyword", query_text)

        raw_documents = (
            db.session.query(
                Conversation.id.label("conversation_id"),
                Conversation.title.label("title"),
                Conversation.updated_at.label("updated_at"),
                User.username.label("username"),
                User.email.label("email"),
                ConversationDocument.content.label("content"),
            )
            .select_from(ConversationDocument)
            .join(Conversation, Conversation.id == ConversationDocument.conversation_id)
            .join(User, User.id == Conversation.user_id)
            .filter(cast(ConversationDocument.content, Text).ilike(pattern, escape="\\"))
            .order_by(Conversation.updated_at.desc())
            .limit(candidate_limit * 5)
            .all()
        )
        raw_keyword_rows = []
        for document_row in raw_documents:
            key = ("direct", int(document_row.conversation_id))
            existing = candidates.get(key)
            if existing and "keyword" in existing["_sources"]:
                continue
            message_matches = [
                message for message in _valid_messages(
                    SimpleNamespace(content=document_row.content)
                )
                if query_text.casefold() in _message_text_for_keyword_search(message).casefold()
            ]
            if not message_matches:
                continue
            matched_message = max(
                message_matches,
                key=lambda message: len(_message_text_for_keyword_search(message)),
            )
            label = "사용자" if matched_message.get("role") == "user" else "AI"
            raw_keyword_rows.append(SimpleNamespace(
                conversation_id=document_row.conversation_id,
                title=document_row.title,
                updated_at=document_row.updated_at,
                username=document_row.username,
                email=document_row.email,
                match_text=f"{label}: {_message_text_for_keyword_search(matched_message)}",
                distance=None,
            ))
            if len(raw_keyword_rows) >= candidate_limit:
                break
        _merge_admin_search_rows(candidates, raw_keyword_rows, "direct", "keyword", query_text)

    if scope in {"all", "groups"}:
        group_base = (
            db.session.query(
                GroupMessage.room_id.label("group_id"),
                GroupMessage.id.label("message_id"),
                GroupRoom.name.label("title"),
                GroupMessage.sender_name.label("sender_name"),
                GroupMessage.created_at.label("created_at"),
                GroupMessageEmbedding.chunk_text.label("match_text"),
            )
            .select_from(GroupMessageEmbedding)
            .join(GroupMessage, GroupMessage.id == GroupMessageEmbedding.message_id)
            .join(GroupRoom, GroupRoom.id == GroupMessageEmbedding.room_id)
            .filter(GroupMessageEmbedding.embedding_model == EMBEDDING_MODEL)
        )

        if vectors:
            try:
                distance = GroupMessageEmbedding.embedding.cosine_distance(vectors[0])
                semantic_rows = (
                    group_base.add_columns(distance.label("distance"))
                    .filter(distance <= 0.65)
                    .order_by(distance)
                    .limit(candidate_limit)
                    .all()
                )
                _merge_admin_search_rows(candidates, semantic_rows, "group", "semantic", query_text)
                semantic_query_count += 1
            except Exception:
                db.session.rollback()
                semantic_query_failed = True
                current_app.logger.exception("관리자 그룹 메시지 벡터 검색 오류")

        keyword_rows = (
            group_base.add_columns(literal(None).label("distance"))
            .filter(GroupMessageEmbedding.chunk_text.ilike(pattern, escape="\\"))
            .order_by(
                func.strpos(func.lower(GroupMessageEmbedding.chunk_text), query_text.lower()),
                GroupMessage.created_at.desc(),
                GroupMessageEmbedding.chunk_no.asc(),
            )
            .limit(candidate_limit)
            .all()
        )
        _merge_admin_search_rows(candidates, keyword_rows, "group", "keyword", query_text)

        raw_keyword_rows = []
        for row in (
            db.session.query(
                GroupMessage.room_id.label("group_id"),
                GroupMessage.id.label("message_id"),
                GroupRoom.name.label("title"),
                GroupMessage.sender_name.label("sender_name"),
                GroupMessage.created_at.label("created_at"),
                GroupMessage.content.label("match_text"),
            )
            .select_from(GroupMessage)
            .join(GroupRoom, GroupRoom.id == GroupMessage.room_id)
            .filter(GroupMessage.content.ilike(pattern, escape="\\"))
            .order_by(GroupMessage.created_at.desc())
            .limit(candidate_limit)
            .all()
        ):
            key = ("group", int(row.message_id))
            existing = candidates.get(key)
            if existing and "keyword" in existing["_sources"]:
                continue
            raw_keyword_rows.append(SimpleNamespace(
                group_id=row.group_id,
                message_id=row.message_id,
                title=row.title,
                sender_name=row.sender_name,
                created_at=row.created_at,
                match_text=f"[{row.sender_name}] {row.match_text or ''}",
                distance=None,
            ))
        _merge_admin_search_rows(candidates, raw_keyword_rows, "group", "keyword", query_text)

    results = []
    for hit in candidates.values():
        sources = hit.pop("_sources")
        hit["match_type"] = "both" if len(sources) > 1 else next(iter(sources), "keyword")
        hit["rank_score"] = hit.pop("_rank_score")
        hit["sort_date"] = _iso(hit["created_at"]) or ""
        if hit["similarity"] is not None:
            hit["similarity"] = round(hit["similarity"], 4)
        results.append(hit)
    results.sort(key=lambda item: (item["rank_score"], item["sort_date"]), reverse=True)
    results = results[:candidate_limit]

    semantic_available = bool(vectors) and semantic_query_count > 0
    if semantic_available and semantic_query_failed:
        notice = "일부 대화 유형의 의미 검색에 실패해 나머지 의미 검색과 키워드 결과를 표시합니다."
    elif semantic_available:
        notice = None
    else:
        notice = "임베딩 검색을 사용할 수 없어 키워드 결과만 표시합니다."
    return jsonify({
        "query": query_text,
        "scope": scope,
        "semantic_available": semantic_available,
        "notice": notice,
        "results": [{
            **{key: value for key, value in item.items() if key != "sort_date"},
            "created_at": _iso(item["created_at"]),
        } for item in results],
    }), 200


def _group_message_json(message, attachment_map):
    model_name = None
    sender_name = message.sender_name
    if message.sender_type == "ai" and sender_name.startswith("AI · "):
        model_name = sender_name[5:]
        sender_name = "AI"
    attachments = [
        {
            "id": item.id,
            "name": item.original_name,
            "mime_type": item.file_type,
            "size": item.file_size,
        }
        for item in attachment_map.get(message.id, [])
    ]
    return {
        "id": message.id,
        "user_id": message.user_id,
        "sender_name": sender_name,
        "sender_type": message.sender_type,
        "content": message.content,
        "model_name": model_name,
        "created_at": _iso(message.created_at),
        "attachments": attachments,
    }


@bp.get("/api/admin/groups")
@admin_api_required
def list_group_rooms():
    search = (request.args.get("q") or "").strip()[:120]
    query = GroupRoom.query
    if search:
        pattern = f"%{search}%"
        matching_room_ids = (
            db.session.query(GroupMember.room_id)
            .join(User, User.id == GroupMember.user_id)
            .filter(or_(User.username.ilike(pattern), User.email.ilike(pattern)))
        )
        query = query.filter(or_(
            GroupRoom.name.ilike(pattern),
            GroupRoom.id.cast(String).ilike(pattern),
            GroupRoom.id.in_(matching_room_ids),
        ))
    rooms = query.order_by(GroupRoom.updated_at.desc(), GroupRoom.id.desc()).limit(250).all()
    room_ids = [room.id for room in rooms]
    message_counts = {}
    member_rows = {}
    if room_ids:
        message_counts = dict(
            db.session.query(GroupMessage.room_id, func.count(GroupMessage.id))
            .filter(GroupMessage.room_id.in_(room_ids))
            .group_by(GroupMessage.room_id)
            .all()
        )
        for room_id, username in (
            db.session.query(GroupMember.room_id, User.username)
            .join(User, User.id == GroupMember.user_id)
            .filter(GroupMember.room_id.in_(room_ids))
            .order_by(GroupMember.joined_at.asc())
            .all()
        ):
            member_rows.setdefault(room_id, []).append(username)

    result = []
    for room in rooms:
        latest = (
            GroupMessage.query.filter_by(room_id=room.id)
            .order_by(GroupMessage.id.desc())
            .first()
        )
        model_names = set()
        if latest and latest.sender_type == "ai" and latest.sender_name.startswith("AI · "):
            model_names.add(latest.sender_name[5:])
        result.append({
            "id": room.id,
            "name": room.name,
            "created_at": _iso(room.created_at),
            "updated_at": _iso(room.updated_at),
            "member_count": len(member_rows.get(room.id, [])),
            "members": member_rows.get(room.id, []),
            "message_count": int(message_counts.get(room.id, 0)),
            "preview": (" ".join(str(latest.content or "").split())[:150] if latest else "메시지가 없습니다."),
            "models": sorted(model_names),
        })
    return jsonify({"groups": result, "total_count": len(result)}), 200


@bp.get("/api/admin/groups/<int:room_id>")
@admin_api_required
def get_group_detail(room_id):
    room = db.session.get(GroupRoom, room_id)
    if not room:
        return jsonify({"message": "그룹 대화를 찾을 수 없습니다."}), 404

    participants = (
        db.session.query(User.id, User.username, User.email, GroupMember.joined_at)
        .join(GroupMember, GroupMember.user_id == User.id)
        .filter(GroupMember.room_id == room.id)
        .order_by(GroupMember.joined_at.asc())
        .all()
    )
    total_count = GroupMessage.query.filter_by(room_id=room.id).count()
    focus_message_id = request.args.get("focus_message_id", type=int)
    focused_message = (
        GroupMessage.query.filter_by(room_id=room.id, id=focus_message_id).first()
        if focus_message_id else None
    )
    if focused_message:
        before = (
            GroupMessage.query.filter(
                GroupMessage.room_id == room.id,
                GroupMessage.id < focused_message.id,
            )
            .order_by(GroupMessage.id.desc())
            .limit(2499)
            .all()
        )
        after = (
            GroupMessage.query.filter(
                GroupMessage.room_id == room.id,
                GroupMessage.id > focused_message.id,
            )
            .order_by(GroupMessage.id.asc())
            .limit(2500)
            .all()
        )
        messages = sorted([*before, focused_message, *after], key=lambda item: item.id)
    else:
        messages = list(reversed((
            GroupMessage.query.filter_by(room_id=room.id)
            .order_by(GroupMessage.id.desc())
            .limit(5000)
            .all()
        )))
    attachments = []
    if messages:
        attachments = GroupAttachment.query.filter(
            GroupAttachment.room_id == room.id,
            GroupAttachment.message_id.in_([message.id for message in messages]),
        ).order_by(GroupAttachment.id.asc()).all()
    attachment_map = {}
    for item in attachments:
        attachment_map.setdefault(item.message_id, []).append(item)

    return jsonify({
        "group": {
            "id": room.id,
            "name": room.name,
            "created_at": _iso(room.created_at),
            "updated_at": _iso(room.updated_at),
            "message_count": total_count,
            "shown_message_count": len(messages),
        },
        "participants": [{
            "id": item.id,
            "username": item.username,
            "email": item.email,
            "joined_at": _iso(item.joined_at),
        } for item in participants],
        "messages": [_group_message_json(message, attachment_map) for message in messages],
    }), 200


@bp.get("/api/admin/group-attachments/<int:attachment_id>")
@admin_api_required
def get_group_attachment_admin(attachment_id):
    attachment = db.session.get(GroupAttachment, attachment_id)
    if not attachment or not (
        attachment.file_path.startswith("group_uploaded_")
        or attachment.file_path.startswith("group_generated_")
    ):
        return jsonify({"message": "파일을 찾을 수 없습니다."}), 404
    folder = os.path.realpath(media_storage_dir())
    path = os.path.realpath(os.path.join(folder, attachment.file_path))
    if os.path.dirname(path) != folder or not os.path.isfile(path):
        return jsonify({"message": "파일을 찾을 수 없습니다."}), 404
    mime_type = attachment.file_type or mimetypes.guess_type(attachment.original_name)[0] or "application/octet-stream"
    response = send_from_directory(
        folder,
        attachment.file_path,
        mimetype=mime_type,
        as_attachment=not mime_type.startswith("image/") or mime_type == "image/svg+xml",
        download_name=attachment.original_name,
        max_age=0,
    )
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
