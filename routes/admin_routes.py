from datetime import timezone

from flask import Blueprint, jsonify, render_template, request
from sqlalchemy import desc, func, or_

from extensions import db
from models import Conversation, ConversationDocument, User
from services.admin_auth import admin_api_required, admin_page_required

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
