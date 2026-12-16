
import os
from datetime import timedelta

from extensions import db
from models import Attachment, ConversationDocument, ConversationEmbedding, utc_now
from services.media_storage import cleanup_generated_files, media_storage_dir


def get_expired_files():
    retention_days = int(os.getenv("UPLOAD_RETENTION_DAYS", "30"))
    if retention_days < 1:
        raise ValueError("UPLOAD_RETENTION_DAYS는 1 이상이어야 합니다.")

    cutoff = utc_now() - timedelta(days=retention_days)

    return (
        Attachment.query
        .filter(
            Attachment.file_path.startswith("uploaded_"),
            Attachment.created_at < cutoff,
        )
        .all()
    )


def preview_expired_files():
    files = get_expired_files()

    for file in files:
        print(
            f"ID: {file.id}, "
            f"파일명: {file.original_name}, "
            f"경로: {os.path.join(media_storage_dir(), file.file_path)}"
        )

    print(f"삭제 대상: {len(files)}개")


def cleanup_expired_files():
    files = get_expired_files()
    deleted_paths = []

    try:
        for file in files:
            document = db.session.get(
                ConversationDocument,
                file.conversation_id,
                with_for_update=True,
            )

            if document:
                messages = []
                changed = False

                for original in (document.content or {}).get("messages", []):
                    message = original.copy()
                    attachment = message.get("attachment")

                    if (
                        isinstance(attachment, dict)
                        and str(attachment.get("id")) == str(file.id)
                    ):
                        message.pop("attachment", None)
                        message.pop("attachment_name", None)
                        message.pop("attachment_text", None)
                        changed = True

                    messages.append(message)

                if changed:
                    content = dict(document.content or {})
                    content["messages"] = messages
                    document.content = content
                    document.version += 1
                    document.updated_at = utc_now()

                    ConversationEmbedding.query.filter_by(
                        conversation_id=file.conversation_id
                    ).delete(synchronize_session=False)

            deleted_paths.append(
                os.path.join(media_storage_dir(), file.file_path)
            )
            db.session.delete(file)

        db.session.commit()

    except Exception:
        db.session.rollback()
        raise

    cleanup_generated_files(deleted_paths)
    print(f"정리 완료: {len(files)}개")
