def make_conversation_title(message):
    cleaned_message = " ".join(message.split())
    maximum_length = 30
    return cleaned_message if len(cleaned_message) <= maximum_length else cleaned_message[:maximum_length] + "…"


def normalize_provider(provider):
    provider = (provider or "gpt").lower()
    if "claude" in provider:
        return "claude"
    if "gemini" in provider:
        return "gemini"
    return "gpt"

