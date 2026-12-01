"""Private local storage for generated media and uploaded attachments."""
import os
import tempfile
import uuid
from pathlib import Path

from flask import current_app, g

from sqlalchemy import func

from extensions import db
from models import (
    Attachment,
    Conversation,
    GroupAttachment,
    GroupMember,
    GroupRoom,
)


def media_storage_dir():
    """Return a writable, stable directory for uploaded/generated files.

    A configured path is preferred, but a bad Windows ACL, a read-only deploy
    directory, or a missing parent must not make every document generation fail.
    The resolved directory is cached for the lifetime of this Flask app so the
    download route always looks in the same place that the writer used.
    """
    cached = current_app.config.get("_RESOLVED_MEDIA_STORAGE_DIR")
    if cached:
        return cached

    configured = current_app.config.get("GENERATED_MEDIA_DIR") or os.getenv("GENERATED_MEDIA_DIR")
    candidates = []
    if configured:
        candidates.append(os.path.abspath(os.path.expanduser(str(configured))))
    candidates.extend([
        os.path.join(current_app.instance_path, "generated_media"),
        os.path.join(current_app.root_path, "generated_media"),
        os.path.join(tempfile.gettempdir(), "isf_ai_platform_media"),
    ])

    seen = set()
    errors = []
    for candidate in candidates:
        candidate = os.path.abspath(candidate)
        if candidate in seen:
            continue
        seen.add(candidate)
        try:
            os.makedirs(candidate, exist_ok=True)
            # Actually test file creation; os.access alone is unreliable on Windows.
            probe_path = os.path.join(candidate, f".write_test_{uuid.uuid4().hex}")
            with open(probe_path, "xb") as probe:
                probe.write(b"ok")
            os.remove(probe_path)
            current_app.config["_RESOLVED_MEDIA_STORAGE_DIR"] = candidate
            if configured and candidate != os.path.abspath(os.path.expanduser(str(configured))):
                current_app.logger.warning(
                    "GENERATED_MEDIA_DIR is not writable; using fallback directory: %s", candidate
                )
            return candidate
        except OSError as error:
            errors.append(f"{candidate}: {error}")

    raise OSError("파일 저장 폴더를 만들거나 쓸 수 없습니다. " + " | ".join(errors))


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

    original_name = (title.strip()[:240] or "생성 이미지") + extension
    attachment = Attachment(
        conversation_id=conversation_id,
        original_name=original_name,
        file_path=stored_name,
        file_type=mime_type,
        file_size=len(image_bytes),
    )
    db.session.add(attachment)
    db.session.flush()
    return {
        "id": attachment.id,
        "title": title.strip()[:240] or "생성 이미지",
        "name": original_name,
        "mime_type": mime_type,
        "url": f"/api/media/{attachment.id}",
    }



def store_generated_file(conversation_id, title, file_bytes, mime_type, extension, user_id=None):
    """Persist an AI-generated document as a private, downloadable attachment."""
    if not isinstance(file_bytes, (bytes, bytearray)) or not file_bytes:
        raise ValueError("생성할 파일 내용이 비어 있습니다.")
    if len(file_bytes) > 15 * 1024 * 1024:
        raise ValueError("생성 파일이 15MB 제한을 초과했습니다.")

    conversation = db.session.get(Conversation, conversation_id)
    if conversation is None or (user_id is not None and conversation.user_id != user_id):
        raise ValueError("파일을 저장할 대화방을 찾을 수 없습니다.")

    extension = str(extension or "").lower()
    if not extension.startswith(".") or len(extension) > 10 or not extension[1:].isalnum():
        raise ValueError("파일 확장자가 올바르지 않습니다.")

    safe_title = os.path.basename(str(title or "생성 파일")).replace("\\", "_")[:220].strip()
    if not safe_title:
        safe_title = "생성 파일"
    if not safe_title.lower().endswith(extension):
        safe_title += extension

    stored_name = f"generated_{uuid.uuid4().hex}{extension}"
    folder = media_storage_dir()
    os.makedirs(folder, exist_ok=True)
    full_path = os.path.join(folder, stored_name)
    with open(full_path, "wb") as output:
        output.write(bytes(file_bytes))

    if not hasattr(g, "generated_media_paths"):
        g.generated_media_paths = []
    g.generated_media_paths.append(full_path)

    attachment = Attachment(
        conversation_id=conversation.id,
        original_name=safe_title,
        file_path=stored_name,
        file_type=str(mime_type or "application/octet-stream")[:255],
        file_size=len(file_bytes),
    )
    db.session.add(attachment)
    db.session.flush()
    return {
        "id": attachment.id,
        "title": safe_title,
        "name": safe_title,
        "mime_type": attachment.file_type,
        "size": attachment.file_size,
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
        "application/x-hwp": ".hwp", "application/vnd.hancom.hwpx": ".hwpx",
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


def _store_group_file(room_id, message_id, user_id, name, content, mime_type,
                      extension, prefix, max_bytes):
    if not isinstance(content, (bytes, bytearray)) or not content:
        raise ValueError("첨부파일 내용이 비어 있습니다.")
    if len(content) > max_bytes:
        raise ValueError("첨부파일 크기가 허용 한도를 초과했습니다.")
    room = db.session.get(GroupRoom, room_id)
    if room is None:
        raise ValueError("그룹 대화방을 찾을 수 없습니다.")
    if user_id is not None and not GroupMember.query.filter_by(
        room_id=room_id, user_id=user_id
    ).first():
        raise ValueError("그룹 참여자만 파일을 저장할 수 있습니다.")

    extension = str(extension or "").lower()
    if not extension.startswith(".") or len(extension) > 12 or not extension[1:].isalnum():
        extension = ""
    safe_name = os.path.basename(str(name or "첨부파일").replace("\\", "/"))[:255].strip()
    if not safe_name:
        safe_name = "첨부파일" + extension

    if prefix == "group_uploaded_" and user_id is not None:
        max_storage = int(os.getenv("MAX_USER_STORAGE_MB", "100")) * 1024 * 1024
        used_storage = (
            db.session.query(func.coalesce(func.sum(GroupAttachment.file_size), 0))
            .filter(
                GroupAttachment.uploaded_by == user_id,
                GroupAttachment.file_path.startswith("group_uploaded_"),
            )
            .scalar()
        )
        if used_storage + len(content) > max_storage:
            raise ValueError(
                f"사용자당 업로드 파일은 최대 {max_storage // (1024 * 1024)}MB까지 저장할 수 있습니다."
            )

    stored_name = f"{prefix}{uuid.uuid4().hex}{extension}"
    folder = media_storage_dir()
    os.makedirs(folder, exist_ok=True)
    full_path = os.path.join(folder, stored_name)
    with open(full_path, "xb") as output:
        output.write(bytes(content))
    if not hasattr(g, "generated_media_paths"):
        g.generated_media_paths = []
    g.generated_media_paths.append(full_path)

    attachment = GroupAttachment(
        room_id=room_id,
        message_id=message_id,
        uploaded_by=user_id,
        original_name=safe_name,
        file_path=stored_name,
        file_type=str(mime_type or "application/octet-stream")[:255],
        file_size=len(content),
    )
    db.session.add(attachment)
    db.session.flush()
    return {
        "id": attachment.id,
        "name": attachment.original_name,
        "title": attachment.original_name,
        "url": f"/api/groups/attachments/{attachment.id}",
        "mime_type": attachment.file_type,
        "size": attachment.file_size,
    }


def store_group_uploaded_attachment(room_id, message_id, user_id, name, content, mime_type):
    if len(content or b"") > 10 * 1024 * 1024:
        raise ValueError("첨부파일은 10MB 이하만 업로드할 수 있습니다.")
    extension = Path(str(name or "")).suffix.lower()[:12]
    return _store_group_file(
        room_id, message_id, user_id, name, content, mime_type,
        extension, "group_uploaded_", 10 * 1024 * 1024,
    )


def store_group_generated_file(room_id, title, file_bytes, mime_type, extension,
                               user_id=None, message_id=None):
    safe_title = os.path.basename(str(title or "생성 파일").replace("\\", "/"))[:240].strip()
    extension = str(extension or "").lower()
    if not extension.startswith(".") or len(extension) > 10 or not extension[1:].isalnum():
        raise ValueError("파일 확장자가 올바르지 않습니다.")
    if not safe_title:
        safe_title = "생성 파일"
    if not safe_title.lower().endswith(extension):
        safe_title += extension
    return _store_group_file(
        room_id, message_id, user_id, safe_title, file_bytes, mime_type,
        extension, "group_generated_", 15 * 1024 * 1024,
    )


def store_group_generated_image(room_id, title, image_bytes, mime_type="image/png",
                                user_id=None, message_id=None):
    extensions = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
    extension = extensions.get(mime_type)
    if not extension:
        raise ValueError("지원하지 않는 이미지 출력 형식입니다.")
    return store_group_generated_file(
        room_id, title, image_bytes, mime_type, extension,
        user_id=user_id, message_id=message_id,
    )


def cleanup_generated_files(paths):
    folder = os.path.realpath(media_storage_dir())
    for full_path in paths or []:
        resolved = os.path.realpath(full_path)
        if os.path.dirname(resolved) == folder and os.path.basename(resolved).startswith((
            "generated_", "uploaded_", "group_generated_", "group_uploaded_"
        )):
            try:
                os.remove(resolved)
            except FileNotFoundError:
                pass
