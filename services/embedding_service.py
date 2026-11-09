
import os

from openai import OpenAI

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
EMBEDDING_DIMENSIONS = 1536


def _embedding_client():
    api_key = os.getenv("EMBEDDING_API_KEY") or os.getenv("OPENAI_API_KEY")
    return OpenAI(api_key=api_key) if api_key else None


def chunk_messages(messages):
    lines = []

    for message in messages:
        if message.get("role") not in {"user", "assistant"}:
            continue

        role = "사용자" if message["role"] == "user" else "AI"
        content = str(message.get("content") or "").strip()
        attachment_text = str(message.get("attachment_text") or "").strip()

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
    client = _embedding_client()

    if not client or not texts:
        return None

    vectors = []

    for start in range(0, len(texts), 64):
        response = client.embeddings.create(
            model=EMBEDDING_MODEL,
            input=texts[start:start + 64],
            dimensions=EMBEDDING_DIMENSIONS,
        )
        vectors.extend(item.embedding for item in response.data)

    return vectors


def index_appended_messages(conversation_id, source_version, messages, replace=False):
    from extensions import db
    from models import ConversationEmbedding

    chunks = chunk_messages(messages)

    if not chunks:
        ConversationEmbedding.query.filter_by(
            conversation_id=conversation_id
        ).delete(synchronize_session=False)
        return 0

    vectors = embed_texts(chunks)

    if not vectors:
        return 0

    ConversationEmbedding.query.filter_by(
        conversation_id=conversation_id
    ).delete(synchronize_session=False)

    for chunk_no, (text, vector) in enumerate(zip(chunks, vectors)):
        db.session.add(
            ConversationEmbedding(
                conversation_id=conversation_id,
                chunk_no=chunk_no,
                source_version=source_version,
                chunk_text=text,
                embedding=vector,
                embedding_model=EMBEDDING_MODEL,
            )
        )

    return len(chunks)

    ConversationEmbedding.query.filter_by(
        conversation_id=conversation_id
    ).delete(synchronize_session=False)

    db.session.add(
        ConversationEmbedding(
            conversation_id=conversation_id,
            chunk_no=0,
            source_version=source_version,
            chunk_text=text,
            embedding=vectors[0],
            embedding_model=EMBEDDING_MODEL,
        )
    )

    return 1


def search_past_conversations(user_id, conversation_id, question, limit=3):
    from extensions import db
    from models import Conversation, ConversationDocument, ConversationEmbedding

    if not question or not question.strip():
        return []

    vectors = embed_texts([question])

    if not vectors:
        return []

    distance = ConversationEmbedding.embedding.cosine_distance(vectors[0])

    results = (
        db.session.query(
            Conversation.id.label("conversation_id"),
            ConversationDocument.content,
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

        content = row.content or {}
        messages = content.get("messages", [])

        if not isinstance(messages, list) or not messages:
            continue

        seen.add(row.conversation_id)
        conversations.append(messages)

        if len(conversations) >= limit:
            break

    return conversations
