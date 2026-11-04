"""Optional, batched conversation indexing for pgvector."""
import os

from openai import OpenAI

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
EMBEDDING_DIMENSIONS = 1536
MAX_CHUNK_CHARS = 1800


def _embedding_client():
    api_key = os.getenv("EMBEDDING_API_KEY") or os.getenv("OPENAI_API_KEY")
    return OpenAI(api_key=api_key) if api_key else None


def chunk_messages(messages):
    chunks = []
    current = []
    current_chars = 0
    for message in messages:
        role = "사용자" if message.get("role") == "user" else "AI"
        assets = message.get("assets") or []
        if assets:
            # Generated file/image payloads are represented semantically by
            # their short title only; binary/file output never enters vectors.
            text = "\n".join(str(asset.get("title", "")).strip() for asset in assets if isinstance(asset, dict))
        else:
            text = str(message.get("content", "")).strip()
            attachment_text = str(message.get("attachment_text", "")).strip()
            if attachment_text:
                text += f"\n첨부파일 내용: {attachment_text}"
        if not text:
            continue
        line = f"{role}: {text}"
        max_line_chars = MAX_CHUNK_CHARS - len(role) - 12
        parts = [line] if len(line) <= MAX_CHUNK_CHARS else [
            f"{role} (계속): {text[index:index + max_line_chars]}"
            for index in range(0, len(text), max_line_chars)
        ]
        for part in parts:
            if current and current_chars + len(part) + 1 > MAX_CHUNK_CHARS:
                chunks.append("\n".join(current))
                current, current_chars = [], 0
            current.append(part)
            current_chars += len(part)
    if current:
        chunks.append("\n".join(current))
    return chunks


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
    """Store only newly appended chunks; rebuild on edits to an old snapshot."""
    chunks = chunk_messages(messages)
    vectors = embed_texts(chunks)
    if vectors is None:
        return 0

    from extensions import db
    from models import ConversationEmbedding

    if replace:
        ConversationEmbedding.query.filter_by(conversation_id=conversation_id).delete(
            synchronize_session=False
        )

    existing_count = ConversationEmbedding.query.filter_by(
        conversation_id=conversation_id
    ).count()
    for index, (chunk, vector) in enumerate(zip(chunks, vectors), start=existing_count):
        db.session.add(ConversationEmbedding(
            conversation_id=conversation_id,
            chunk_no=index,
            source_version=source_version,
            chunk_text=chunk,
            embedding=vector,
            embedding_model=EMBEDDING_MODEL,
        ))
    return len(chunks)
