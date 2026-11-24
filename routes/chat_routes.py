
import os
from datetime import timezone

from flask import Blueprint, Response, current_app, g, jsonify, request, send_from_directory, session
from openai import OpenAI
from sqlalchemy import desc

from extensions import db
from models import Attachment, Conversation, ConversationDocument, utc_now
from services.ai_service import generate_ai_answer
from services.chat_helpers import make_conversation_title, normalize_provider
from services.conversation_context import MAX_TURN_CHARS, compact_history, build_memory_context
from services.embedding_service import index_appended_messages, search_past_conversations
from services.file_analysis import prepare_attachment
from services.media_storage import cleanup_generated_files, media_storage_dir, store_uploaded_attachment
from services.project_classifier import classify_project
from services.tool_registry import tool_capability_status

bp = Blueprint("chats", __name__)

MAX_CONVERSATIONS_PER_USER = int(
    os.getenv("MAX_CONVERSATIONS_PER_USER", "10")
)


@bp.route("/api/tools/status", methods=["GET"])
def get_tool_status():
    if not session.get("user_id"):
        return jsonify({"message": "로그인이 필요합니다."}), 401
    return jsonify(tool_capability_status()), 200


@bp.route("/api/media/<int:attachment_id>", methods=["GET"])
def get_generated_media(attachment_id):
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"message": "로그인이 필요합니다."}), 401

    attachment = (
        db.session.query(Attachment)
        .join(Conversation, Conversation.id == Attachment.conversation_id)
        .filter(Attachment.id == attachment_id, Conversation.user_id == user_id)
        .first()
    )
    if not attachment or not attachment.file_path.startswith(("generated_", "uploaded_")):
        return jsonify({"message": "파일을 찾을 수 없습니다."}), 404

    inline = attachment.file_type.startswith("image/")
    response = send_from_directory(
        media_storage_dir(),
        attachment.file_path,
        mimetype=attachment.file_type,
        as_attachment=not inline,
        download_name=attachment.original_name,
        max_age=0,
    )
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@bp.route("/api/speech/synthesize", methods=["POST"])
def synthesize_speech():
    if not session.get("user_id"):
        return jsonify({"message": "로그인이 필요합니다."}), 401

    data = request.get_json(silent=True) or {}
    text = str(data.get("text") or "").strip()
    if not text or len(text) > 4000:
        return jsonify({"message": "음성으로 변환할 문장은 1~4000자여야 합니다."}), 400

    api_key = current_app.config.get("OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")
    if not api_key:
        return jsonify({"message": "음성 출력을 사용하려면 OPENAI_API_KEY를 설정해야 합니다."}), 503

    try:
        audio = OpenAI(api_key=api_key).audio.speech.create(
            model=os.getenv("TTS_MODEL", "gpt-4o-mini-tts"),
            voice=os.getenv("TTS_VOICE", "coral"),
            input=text,
            instructions="한국어로 자연스럽고 또렷하게 읽어 주세요.",
            response_format="mp3",
        )
        return Response(
            audio.read(),
            mimetype="audio/mpeg",
            headers={"Cache-Control": "no-store"},
        )
    except Exception:
        current_app.logger.exception("음성 합성 오류")
        return jsonify({"message": "음성 생성에 실패했습니다."}), 502


def _as_utc_iso(value):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


@bp.route("/api/chats", methods=["GET"])
def get_user_chats():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"threads": []}), 200

    conversations = (
        Conversation.query.filter_by(user_id=user_id)
        .order_by(desc(Conversation.updated_at))
        .all()
    )
    return jsonify({
        "threads": [
            {
                "id": item.id,
                "title": item.title,
                "created_at": _as_utc_iso(item.created_at),
                "project_id": item.project_id,
            }
            for item in conversations
        ]
    }), 200


@bp.route("/api/chats/<int:conversation_id>", methods=["GET"])
def get_chat_messages(conversation_id):
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"message": "로그인이 필요합니다."}), 401

    conversation = Conversation.query.filter_by(
        id=conversation_id,
        user_id=user_id,
    ).first()
    if not conversation:
        return jsonify({"message": "대화 내역을 찾을 수 없습니다."}), 404

    document = db.session.get(ConversationDocument, conversation.id)
    messages = (document.content or {}).get("messages", []) if document else []

    return jsonify({
        "thread_id": conversation.id,
        "conversation_id": conversation.id,
        "title": conversation.title,
        "project_id": conversation.project_id,
        "messages": messages,
        "version": document.version if document else 0,
    }), 200


@bp.route("/api/chats/<int:conversation_id>/sync", methods=["POST"])
def sync_chat_document(conversation_id):
    """Persist a browser-buffered conversation snapshot in one JSONB write."""
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"message": "로그인이 필요합니다."}), 401

    conversation = Conversation.query.filter_by(
        id=conversation_id, user_id=user_id
    ).with_for_update().first()
    if not conversation:
        return jsonify({"message": "대화 내역을 찾을 수 없습니다."}), 404

    data = request.get_json(silent=True) or {}
    messages = data.get("messages")
    expected_version = data.get("expected_version")

    if not isinstance(messages, list) or len(messages) > 2000:
        return jsonify({"message": "대화 메시지 형식이 올바르지 않습니다."}), 400
    if not isinstance(expected_version, int) or expected_version < 0:
        return jsonify({"message": "대화 버전 정보가 올바르지 않습니다."}), 400

    normalized_messages = []
    for item in messages:
        if not isinstance(item, dict) or item.get("role") not in {"user", "assistant"}:
            return jsonify({"message": "대화 메시지 형식이 올바르지 않습니다."}), 400

        content = item.get("content", "")
        if not isinstance(content, str) or len(content) > 500_000:
            return jsonify({"message": "메시지가 허용된 크기를 초과했습니다."}), 413

        attachment_text = item.get("attachment_text", "")
        if not isinstance(attachment_text, str) or len(attachment_text) > 35_000:
            return jsonify({"message": "첨부파일에서 추출한 텍스트가 허용된 크기를 초과했습니다."}), 413

        normalized_messages.append({
            "id": str(item.get("id") or ""),
            "role": item["role"],
            "content": content,
            **({"provider": str(item["provider"])} if item.get("provider") else {}),
            **({"model": str(item["model"])} if item.get("model") else {}),
            **({"created_at": str(item["created_at"])} if item.get("created_at") else {}),
            **({"attachment_name": str(item["attachment_name"])[:255]} if item.get("attachment_name") else {}),
            **({"attachment_text": attachment_text} if attachment_text else {}),
            **({"attachment": item["attachment"]} if isinstance(item.get("attachment"), dict) else {}),
            **({"assets": item.get("assets", [])} if isinstance(item.get("assets"), list) else {}),
        })

    for item in normalized_messages:
        assets = item.get("assets", [])
        if len(assets) > 5:
            return jsonify({"message": "메시지에 연결할 수 있는 생성 파일은 5개까지입니다."}), 400

        verified_assets = []
        for asset in assets:
            if not isinstance(asset, dict):
                return jsonify({"message": "파일 참조 형식이 올바르지 않습니다."}), 400

            try:
                asset_id = int(asset.get("id"))
            except (TypeError, ValueError):
                return jsonify({"message": "파일 참조 형식이 올바르지 않습니다."}), 400

            stored_asset = Attachment.query.filter_by(
                id=asset_id, conversation_id=conversation.id
            ).first()
            if not stored_asset or not stored_asset.file_path.startswith("generated_"):
                return jsonify({"message": "대화에 속하지 않은 파일 참조입니다."}), 400

            verified_assets.append({
                "id": asset_id,
                "title": str(asset.get("title") or stored_asset.original_name)[:240],
                "url": f"/api/media/{asset_id}",
                "mime_type": stored_asset.file_type,
            })

        if verified_assets:
            item["assets"] = verified_assets
        else:
            item.pop("assets", None)

        file_ref = item.get("attachment")
        if file_ref is not None:
            try:
                file_id = int(file_ref.get("id"))
            except (TypeError, ValueError):
                return jsonify({"message": "첨부파일 참조 형식이 올바르지 않습니다."}), 400

            stored_file = Attachment.query.filter_by(
                id=file_id, conversation_id=conversation.id
            ).first()
            if stored_file is None:
                item.pop("attachment", None)
                item.pop("attachment_name", None)
                item.pop("attachment_text", None)
                continue

            if (
                not stored_file.file_path.startswith("uploaded_")
                or (stored_file.message_id and stored_file.message_id != item["id"])
            ):
                return jsonify({"message": "대화에 연결된 첨부파일이 아닙니다."}), 400

            item["attachment"] = {
                "id": stored_file.id,
                "name": stored_file.original_name,
                "url": f"/api/media/{stored_file.id}",
                "mime_type": stored_file.file_type,
                "size": stored_file.file_size,
            }

    document = db.session.get(
        ConversationDocument, conversation.id, with_for_update=True
    )
    current_version = document.version if document else 0

    if document and normalized_messages == (document.content or {}).get("messages", []):
        return jsonify({"version": current_version, "saved": True}), 200

    if current_version != expected_version:
        return jsonify({
            "message": "다른 탭에서 대화가 갱신되었습니다. 최신 대화를 다시 불러와 주세요.",
            "version": current_version,
        }), 409

    old_messages = list((document.content or {}).get("messages", [])) if document else []
    is_append = (
        len(normalized_messages) >= len(old_messages)
        and normalized_messages[:len(old_messages)] == old_messages
    )
    new_messages = (
        normalized_messages[len(old_messages):]
        if is_append else normalized_messages
    )

    now = utc_now()
    next_version = current_version + 1

    if document is None:
        document = ConversationDocument(
            conversation_id=conversation.id,
            content={"messages": normalized_messages},
            version=next_version,
            updated_at=now,
        )
        db.session.add(document)
    else:
        document.content = {"messages": normalized_messages}
        document.version = next_version
        document.updated_at = now

    indexed_chunks = 0
    try:
        indexed_chunks = index_appended_messages(
            conversation.id,
            next_version,
            normalized_messages,
            replace=True,
        )
    except Exception:
        current_app.logger.exception("대화 임베딩 색인 생성 실패")

    conversation.updated_at = now
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception("대화 묶음 저장 오류")
        return jsonify({"message": "대화 저장에 실패했습니다."}), 500

    return jsonify({
        "version": next_version,
        "saved": True,
        "indexed_chunks": indexed_chunks,
    }), 200


@bp.route("/api/chats/<int:conversation_id>", methods=["DELETE"])
def delete_chat_thread(conversation_id):
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"message": "로그인이 필요합니다."}), 401

    conversation = Conversation.query.filter_by(
        id=conversation_id, user_id=user_id
    ).first()
    if not conversation:
        return jsonify({"message": "대화 내역을 찾을 수 없습니다."}), 404

    try:
        generated_paths = [
            os.path.join(media_storage_dir(), attachment.file_path)
            for attachment in Attachment.query.filter_by(
                conversation_id=conversation.id
            ).all()
            if attachment.file_path.startswith(("generated_", "uploaded_"))
        ]
        db.session.delete(conversation)
        db.session.commit()
        cleanup_generated_files(generated_paths)
        return jsonify({"message": "대화가 성공적으로 삭제되었습니다."}), 200
    except Exception:
        db.session.rollback()
        current_app.logger.exception("대화 삭제 오류")
        return jsonify({"message": "대화 삭제 중 오류가 발생했습니다."}), 500


@bp.route("/api/chat/send", methods=["POST"])
def send_chat_message():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"message": "로그인이 필요합니다."}), 401

    data = request.get_json(silent=True) or {}
    conversation_id = data.get("conversation_id", data.get("thread_id"))
    user_message = (data.get("message") or "").strip()
    provider = normalize_provider(data.get("model", "gpt"))
    file_info = data.get("file")

    if not user_message and not file_info:
        return jsonify({"message": "메시지 또는 파일을 입력해 주세요."}), 400
    if len(user_message) > MAX_TURN_CHARS:
        return jsonify({"message": "한 번에 입력할 수 있는 질문은 20,000자까지입니다."}), 413

    display_prompt = user_message
    if file_info and isinstance(file_info, dict) and file_info.get("name"):
        display_prompt = f"[첨부파일: {file_info['name']}]\n{user_message}"

    conversation = None
    persisted_conversation_id = None
    persisted_attachment = None
    created_conversation = False

    def send_error(message, status):
        payload = {"message": message}
        if persisted_conversation_id is not None:
            payload["thread_id"] = persisted_conversation_id
            payload["conversation_id"] = persisted_conversation_id
        if persisted_attachment is not None:
            payload["attachment"] = persisted_attachment
        return jsonify(payload), status

    try:
        if not conversation_id:
            conversation_count = Conversation.query.filter_by(
                user_id=user_id
            ).count()

            if conversation_count >= MAX_CONVERSATIONS_PER_USER:
                return jsonify({
                    "message": (
                        f"대화방은 최대 {MAX_CONVERSATIONS_PER_USER}개까지 "
                        "생성할 수 있습니다. 기존 대화방을 삭제한 후 다시 시도해 주세요."
                    )
                }), 403

            title = make_conversation_title(display_prompt)
            project = classify_project(user_id, user_message or display_prompt)

            conversation = Conversation(
                user_id=user_id,
                title=title,
                project_id=project.id if project else None,
            )
            db.session.add(conversation)
            db.session.flush()
            created_conversation = True
        else:
            conversation = Conversation.query.filter_by(
                id=conversation_id, user_id=user_id
            ).first()
            if not conversation:
                return jsonify({"message": "대화 내역을 찾을 수 없습니다."}), 404
            persisted_conversation_id = conversation.id

        document = db.session.get(ConversationDocument, conversation.id)
        stored_messages = (
            list((document.content or {}).get("messages", []))
            if document else []
        )

        client_history = data.get("history")
        if isinstance(client_history, list):
            previous_messages = [
                item for item in client_history
                if isinstance(item, dict)
                and item.get("role") in {"user", "assistant"}
                and isinstance(item.get("content"), str)
                and len(item.get("content", "")) <= 500_000
            ][-2000:]
            if previous_messages and previous_messages[-1].get("role") == "user":
                previous_messages = previous_messages[:-1]
        else:
            previous_messages = stored_messages

        previous_messages = compact_history(previous_messages)

        past_conversations = search_past_conversations(
            user_id,
            conversation.id,
            user_message,
        )
        print(f"[Memory] matches={len(past_conversations)}")

        memory_context = build_memory_context(past_conversations)
        history = previous_messages

        if memory_context:
            history = [
                {
                    "role": "user",
                    "content": (
                        "[이전 대화 참고 자료]\n"
                        "아래는 현재 사용자의 과거 대화 기록입니다. "
                        "현재 대화와 구분해서 참고하세요. "
                        "사용자가 직접 말한 정보를 AI의 과거 답변보다 우선하세요.\n\n"
                        f"{memory_context}"
                    ),
                },
                *previous_messages,
            ]

        attachment = prepare_attachment(file_info) if file_info else None
        attachment_text = attachment.get("text", "") if attachment else ""
        pending_attachment = None

        if attachment:
            client_history_for_id = data.get("history")
            message_id = None
            if isinstance(client_history_for_id, list):
                message_id = next((
                    item.get("id")
                    for item in reversed(client_history_for_id)
                    if isinstance(item, dict)
                    and item.get("role") == "user"
                    and item.get("id")
                ), None)

            pending_attachment = store_uploaded_attachment(
                conversation.id,
                message_id,
                attachment["name"],
                attachment["bytes"],
                attachment["mime_type"],
            )

        if created_conversation or pending_attachment:
            db.session.commit()
            if created_conversation:
                persisted_conversation_id = conversation.id
            persisted_attachment = pending_attachment

            if pending_attachment:
                stored_file = db.session.get(
                    Attachment, pending_attachment["id"]
                )
                stored_path = os.path.join(
                    media_storage_dir(), stored_file.file_path
                )
                try:
                    g.generated_media_paths.remove(stored_path)
                except (AttributeError, ValueError):
                    pass

        ai_result = generate_ai_answer(
            provider,
            history,
            user_message,
            attachment,
            user_id,
            conversation.id,
        )

        answer, used_model, generated_assets = ai_result[:3]
        incomplete = len(ai_result) > 3 and bool(ai_result[3])
        actual_tokens = ai_result[4] if len(ai_result) > 4 else 0

        now = utc_now()
        conversation.updated_at = now
        db.session.commit()

    except ValueError as error:
        db.session.rollback()
        cleanup_generated_files(
            getattr(g, "generated_media_paths", [])
        )
        return send_error(str(error), 400)

    except RuntimeError as error:
        db.session.rollback()
        cleanup_generated_files(
            getattr(g, "generated_media_paths", [])
        )
        return send_error(str(error), 503)

    except Exception:
        db.session.rollback()
        cleanup_generated_files(
            getattr(g, "generated_media_paths", [])
        )
        current_app.logger.exception(
            "대화 저장 또는 AI 호출 오류 (%s)", provider
        )
        return send_error(
            f"{provider.upper()} 응답 생성 또는 대화 저장 중 오류가 발생했습니다.",
            500,
        )

    session["request_count"] = session.get("request_count", 0) + 1

    session["used_tokens"] = (
        session.get("used_tokens", 0) + actual_tokens
    )

    return jsonify({
        "thread_id": conversation.id,
        "conversation_id": conversation.id,
        "title": conversation.title,
        "project_id": conversation.project_id,
        "reply": answer,
        "incomplete": incomplete,
        "used_tokens": actual_tokens,
        "provider": provider,
        "model": used_model,
        "document_version": (
            db.session.get(ConversationDocument, conversation.id).version
            if db.session.get(ConversationDocument, conversation.id)
            else 0
        ),
        "attachment_name": attachment.get("name") if attachment else None,
        "attachment_text": attachment_text,
        "attachment": persisted_attachment,
        "assets": generated_assets,
    }), 200
