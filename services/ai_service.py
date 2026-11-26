"""Route a conversation turn to a provider-specific tool protocol adapter."""
from services.openai_api import generate_openai_answer
from services.claude_api import generate_claude_answer
from services.gemini_api import generate_gemini_answer


def generate_ai_answer(
    provider, history, message, attachment=None, user_id=None,
    conversation_id=None, on_delta=None,
):
    """Generate an answer; optionally forward each text chunk to on_delta."""
    if provider == "gemini":
        return generate_gemini_answer(
            history, message, attachment, user_id, conversation_id, on_delta=on_delta
        )
    if provider == "claude":
        return generate_claude_answer(
            history, message, attachment, user_id, conversation_id, on_delta=on_delta
        )
    return generate_openai_answer(
        history, message, attachment, user_id, conversation_id, on_delta=on_delta
    )
