
import os
import logging

from openai import OpenAI, APIError, APIConnectionError, APITimeoutError

logger = logging.getLogger(__name__)

EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL",
    "text-embedding-3-small"
)

EMBEDDING_DIMENSIONS = 1536


def _embedding_client():
    api_key = (
        os.getenv("EMBEDDING_API_KEY")
        or os.getenv("OPENAI_API_KEY")
    )

    if not api_key:
        logger.error("[Embedding] API 키가 설정되지 않았습니다.")
        return None

    return OpenAI(
        api_key=api_key,
        timeout=30.0,
        max_retries=2,
    )


def chunk_messages(messages):
    lines = []

    for message in messages:
        if message.get("role") not in {"user", "assistant"}:
            continue

        role = "사용자" if message["role"] == "user" else "AI"
        content = str(message.get("content") or "").strip()
        attachment_text = str(
            message.get("attachment_text") or ""
        ).strip()

        if attachment_text:
            content += f"\n첨부파일 내용: {attachment_text}"

        if content.strip():
            lines.append(f"{role}: {content.strip()}")

    text = "\n".join(lines)
    chunk_size = 4000

    return [
        text[i:i + chunk_size]
        for i in range(0, len(text), chunk_size)
    ]


def embed_texts(texts):
    if not texts:
        return []

    client = _embedding_client()

    if not client:
        return None

    vectors = []

    for start in range(0, len(texts), 64):
        batch = texts[start:start + 64]

        try:
            response = client.embeddings.create(
                model=EMBEDDING_MODEL,
                input=batch,
                dimensions=EMBEDDING_DIMENSIONS,
            )

            vectors.extend(
                item.embedding for item in response.data
            )

        except APIConnectionError as e:
            logger.error(
                "[Embedding] OpenAI 연결 실패: %s",
                repr(e.__cause__ or e)
            )
            return None

        except APITimeoutError:
            logger.error(
                "[Embedding] API 요청 시간 초과"
            )
            return None

        except APIError as e:
            logger.error(
                "[Embedding] API 오류: status=%s, message=%s",
                getattr(e, "status_code", None),
                str(e)
            )
            return None

        except Exception:
            logger.exception(
                "[Embedding] 예상하지 못한 오류"
            )
            return None

    return vectors


def index_appended_messages(
    conversation_id,
    source_version,
    messages,
    replace=False
):
    from extensions import db
    from models import ConversationEmbedding

    chunks = chunk_messages(messages)

    if not chunks:
        return 0

    existing = ConversationEmbedding.query.filter_by(
        conversation_id=conversation_id
    ).all()

    reusable = {
        row.chunk_text: row.embedding
        for row in existing
        if row.embedding_model == EMBEDDING_MODEL
    }

    missing = list(dict.fromkeys(
        text for text in chunks if text not in reusable
    ))

    if missing:
        vectors = embed_texts(missing)

        if vectors is None or len(vectors) != len(missing):
            logger.warning(
                "[Embedding] 색인 실패. "
                "conversation_id=%s",
                conversation_id
            )
            return 0

        reusable.update(zip(missing, vectors))

    try:
        with db.session.begin_nested():
            ConversationEmbedding.query.filter_by(
                conversation_id=conversation_id
            ).delete(synchronize_session=False)

            for chunk_no, text in enumerate(chunks):
                db.session.add(
                    ConversationEmbedding(
                        conversation_id=conversation_id,
                        chunk_no=chunk_no,
                        source_version=source_version,
                        chunk_text=text,
                        embedding=reusable[text],
                        embedding_model=EMBEDDING_MODEL,
                    )
                )

        logger.info(
            "[Embedding] total=%s, reused=%s, generated=%s",
            len(chunks),
            len(chunks) - len(missing),
            len(missing),
        )

        return len(chunks)

    except Exception:
        logger.exception(
            "[Embedding] DB 저장 실패: conversation_id=%s",
            conversation_id
        )
        raise


def search_past_conversations(
    user_id,
    conversation_id,
    question,
    limit=3
):
    from extensions import db
    from models import (
        Conversation,
        ConversationDocument,
        ConversationEmbedding
    )

    if not question or not question.strip():
        return []

    vectors = embed_texts([question])

    if not vectors:
        logger.warning(
            "[Embedding] 과거 대화 검색 생략: 임베딩 생성 실패"
        )
        return []

    distance = ConversationEmbedding.embedding.cosine_distance(
        vectors[0]
    )

    results = (
        db.session.query(
            Conversation.id.label("conversation_id"),
            ConversationEmbedding.chunk_text,
            distance.label("distance"),
        )
        .join(
            ConversationEmbedding,
            ConversationEmbedding.conversation_id == Conversation.id,
        )
        .join(
            ConversationDocument,
            ConversationDocument.conversation_id == Conversation.id,
        )
        .filter(
            Conversation.user_id == user_id,
            Conversation.id != conversation_id,
            ConversationEmbedding.embedding_model == EMBEDDING_MODEL,
            ConversationEmbedding.source_version == ConversationDocument.version,
        )
        .order_by(distance)
        .limit(max(limit * 5, 10))
        .all()
    )

    conversations = []
    seen = set()

    for row in results:
        if row.conversation_id in seen:
            continue

        if row.distance is None or row.distance > 0.65:
            continue

        if not row.chunk_text:
            continue

        seen.add(row.conversation_id)
        conversations.append(row.chunk_text)

        if len(conversations) >= limit:
            break

    return conversations
