"""Private local storage for generated media and uploaded attachments."""
import os
import uuid
from pathlib import Path

from flask import current_app, g

from sqlalchemy import func

from extensions import db
from models import Attachment, Conversation


def media_storage_dir():
    configured = current_app.config.get("GENERATED_MEDIA_DIR") or os.getenv("GENERATED_MEDIA_DIR")
    return configured or os.path.join(current_app.instance_path, "generated_media")


def store_generated_image(conversation_id, title, image_bytes, mime_type="image/png"):
    if mime_type not in {"image/png", "image/jpeg", "image/webp"}:
        raise ValueError("지원하지 않는 이미지 출력 형식입니다.")
    if len(image_bytes) > 15 * 1024 * 1024:
        raise ValueError("생성 이미지가 15MB 제한을 초과했습니다.")

    extension = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}[mime_type]
    stored_name = f"generated_{uuid.uuid4().hex}{extension}"
    folder = media_storage_dir()
    os.makedirs(folder, exist_ok=True)
    full_path = os.path.join(folder, stored_name)
    with open(full_path, "wb") as output:
        output.write(image_bytes)

    if not hasattr(g, "generated_media_paths"):
        g.generated_media_paths = []
    g.generated_media_paths.append(full_path)

    attachment = Attachment(
        conversation_id=conversation_id,
        original_name=(title.strip()[:240] or "생성 이미지") + extension,
        file_path=stored_name,
        file_type=mime_type,
        file_size=len(image_bytes),
    )
    db.session.add(attachment)
    db.session.flush()
    return {
        "id": attachment.id,
        "title": title.strip()[:240] or "생성 이미지",
        "mime_type": mime_type,
        "url": f"/api/media/{attachment.id}",
    }


def store_uploaded_attachment(conversation_id, message_id, name, content, mime_type):
    if not content or len(content) > 10 * 1024 * 1024:
        raise ValueError("첨부파일은 10MB 이하만 업로드할 수 있습니다.")

    max_storage = int(os.getenv("MAX_USER_STORAGE_MB", "100")) * 1024 * 1024

    conversation = db.session.get(Conversation, conversation_id)

    if conversation is None:
        raise ValueError("대화방을 찾을 수 없습니다.")

    used_storage = (
        db.session.query(func.coalesce(func.sum(Attachment.file_size), 0))
        .join(Conversation, Attachment.conversation_id == Conversation.id)
        .filter(
            Conversation.user_id == conversation.user_id,
            Attachment.file_path.startswith("uploaded_"),
        )
        .scalar()
    )

    if used_storage + len(content) > max_storage:
        raise ValueError(
            f"사용자당 업로드 파일은 최대 "
            f"{max_storage // (1024 * 1024)}MB까지 저장할 수 있습니다. "
            "기존 파일을 정리한 후 다시 시도해 주세요."
        )

    extensions = {
        "image/jpeg": ".jpg", "image/png": ".png", "image/gif": ".gif", "image/webp": ".webp",
        "application/pdf": ".pdf", "text/plain": ".txt", "text/markdown": ".md",
        "text/csv": ".csv", "application/json": ".json", "application/xml": ".xml", "text/xml": ".xml",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
        "audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/mp4": ".m4a", "audio/wav": ".wav",
        "audio/x-wav": ".wav", "audio/ogg": ".ogg", "audio/webm": ".webm", "audio/flac": ".flac",
        "audio/aac": ".aac",
    }
    extension = extensions.get(mime_type) or Path(name).suffix.lower()[:12]
    stored_name = f"uploaded_{uuid.uuid4().hex}{extension}"
    folder = media_storage_dir()
    os.makedirs(folder, exist_ok=True)
    full_path = os.path.join(folder, stored_name)
    with open(full_path, "wb") as output:
        output.write(content)

    if not hasattr(g, "generated_media_paths"):
        g.generated_media_paths = []
    g.generated_media_paths.append(full_path)

    attachment = Attachment(
        conversation_id=conversation_id,
        message_id=(str(message_id)[:100] if message_id else None),
        original_name=(os.path.basename(str(name))[:255] or "첨부파일"),
        file_path=stored_name,
        file_type=mime_type,
        file_size=len(content),
    )
    db.session.add(attachment)
    db.session.flush()
    return {
        "id": attachment.id,
        "name": attachment.original_name,
        "url": f"/api/media/{attachment.id}",
        "mime_type": mime_type,
        "size": attachment.file_size,
    }


def cleanup_generated_files(paths):
    folder = os.path.realpath(media_storage_dir())
    for full_path in paths or []:
        resolved = os.path.realpath(full_path)
        if os.path.dirname(resolved) == folder and os.path.basename(resolved).startswith(("generated_", "uploaded_")):
            try:
                os.remove(resolved)
            except FileNotFoundError:
                pass
