"""Build a compact prompt from messages stored in the JSONB conversation document."""

RECENT_MESSAGE_LIMIT = 10
MAX_HISTORY_CHARS = 12_000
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

def build_memory_context(past_conversations, max_chars=6000):
    memories = []
    remaining = max_chars

    for index, chunk in enumerate(past_conversations, 1):
        if not chunk or remaining <= 0:
            break

        prefix = f"[Memory {index}]\\n"
        separator = 2 if memories else 0
        available = remaining - len(prefix) - separator

        if available <= 0:
            break

        text = prefix + chunk[:available]
        memories.append(text)
        remaining -= len(text) + separator

    return "\\n\\n".join(memories)
