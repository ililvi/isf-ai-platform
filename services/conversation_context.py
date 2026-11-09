"""Build a compact prompt from messages stored in the JSONB conversation document."""

RECENT_MESSAGE_LIMIT = 20
MAX_HISTORY_CHARS = 28_000
MAX_TURN_CHARS = 20_000


def compact_history(messages):
    """Keep recent turns while bounding prompt size sent to paid model APIs."""
    selected = []
    remaining = MAX_HISTORY_CHARS
    for message in reversed(messages[-RECENT_MESSAGE_LIMIT:]):
        role = message.get("role")
        if role not in {"user", "assistant"} or remaining <= 0:
            continue
        content = str(message.get("content", ""))
        attachment_text = str(message.get("attachment_text", ""))
        if attachment_text:
            content += f"\n[첨부파일 내용]\n{attachment_text}"
        if len(content) > remaining:
            content = content[-remaining:]
        selected.append({"role": role, "content": content})
        remaining -= len(content)
    return list(reversed(selected))


def build_chat_context(messages, new_message):
    recent = compact_history(messages)
    lines = []

    for message in recent:
        role = message.get("role")
        label = "사용자" if role == "user" else "AI"
        lines.append(f"{label}: {message.get('content', '')}")

    lines.append(f"사용자: {new_message[-MAX_TURN_CHARS:]}")
    return "\n".join(lines)

def build_memory_context(past_conversations, max_chars=12000):
    memories = []
    remaining = max_chars

    for index, messages in enumerate(past_conversations, 1):
        lines = []

        for message in messages:
            if message.get("role") not in {"user", "assistant"}:
                continue

            role = "사용자" if message["role"] == "user" else "AI"
            content = str(message.get("content", "")).strip()

            if content:
                lines.append(f"{role}: {content}")

        if not lines:
            continue

        text = f"[과거 대화 {index}]\n" + "\n".join(lines)
        text = text[:remaining]

        if text:
            memories.append(text)
            remaining -= len(text)

        if remaining <= 0:
            break

    return "\n\n".join(memories)