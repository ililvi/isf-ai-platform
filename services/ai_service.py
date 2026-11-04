"""Route a conversation turn to a provider-specific tool protocol adapter."""
from services.openai_api import generate_openai_answer
from services.claude_api import generate_claude_answer
from services.gemini_api import generate_gemini_answer


def generate_ai_answer(provider, history, message, attachment=None, user_id=None, conversation_id=None):
    if provider == 'gemini':
        return generate_gemini_answer(history, message, attachment, user_id, conversation_id)
    if provider == 'claude':
        return generate_claude_answer(history, message, attachment, user_id, conversation_id)
    return generate_openai_answer(history, message, attachment, user_id, conversation_id)
