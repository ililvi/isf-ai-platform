"""같은 대화방의 최근 메시지를 읽어 AI에 전달할 문맥 구성 (임베딩 없음)."""
from models import ChatMessage

RECENT_MESSAGE_LIMIT = 20

def build_chat_context(thread_id, new_message):
    recent = (ChatMessage.query.filter_by(thread_id=thread_id)
              .order_by(ChatMessage.id.desc())
              .limit(RECENT_MESSAGE_LIMIT).all())
    recent.reverse()
    lines = [f"{'사용자' if msg.role == 'user' else 'AI'}: {msg.content}" for msg in recent]
    lines.append(f"사용자: {new_message}")
    return "\n".join(lines)
