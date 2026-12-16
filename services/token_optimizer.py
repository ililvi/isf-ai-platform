def get_output_budget(message, attachment=None):
    text = (message or "").strip().lower()

    complex_words = (
        "\uCF54\uB4DC", "\uBD84\uC11D",
        "\uC124\uACC4", "\uAD6C\uD604",
        "\uBCF4\uACE0\uC11C", "\uC804\uCCB4",
        "code", "analysis", "architecture",
        "\uBC30\uD3EC", "\uC608\uC81C",
        "\uD504\uB85C\uADF8\uB798\uBC0D",
        "\uB9AC\uD329\uD1A0\uB9C1",
        "\uB514\uBC84\uAE45",
        "deploy", "implementation", "programming",
        "refactor", "debug",
    )

    detail_words = (
        "\uC790\uC138\uD788", "\uC0C1\uC138",
        "\uBE44\uAD50", "\uC124\uBA85",
        "\uACC4\uC18D", "\uC774\uC5B4\uC11C",
        "detail", "explain", "continue",
    )

    if attachment or any(word in text for word in complex_words):
        return 4096

    if any(word in text for word in detail_words):
        return 2048

    if any(word in text for word in ("\uB274\uC2A4", "\uAE30\uC0AC", "news", "article")):
        return 2048

    if len(text) <= 30:
        return 512

    return 1024


ANSWER_POLICY = (
    " Answer simple questions in 1-3 sentences. "
    "Match detail to the user's request. "
    "Avoid repetition and unnecessary examples. "
    "Use fenced Markdown blocks for code. "
    "Use relevant memory without repeating unrelated history. "
    "Answer clear requests directly without unnecessary follow-up questions. "
    "Focus on the latest user request. "
    "Use previous conversations only when relevant to the current request. "
    "Do not revisit unrelated previous topics. "
    "For news requests, use actual search results and provide individual article URLs when available. "
    "Never claim to have searched or read a page without a successful tool result. "
    "Use available tools immediately for current news, weather, time, and other real-time information without asking for permission. "
    "Use tool results to provide the final answer in the same turn. "
    "For unspecified news regions, default to South Korea when the user asks in Korean. "
    "Include source URLs and publication dates when available. "
    "If a tool fails, report the failure without inventing information."
)


def log_usage(provider, budget, input_tokens, output_tokens, total_tokens, reason):
    print(
        f"[{provider}] budget={budget}, "
        f"input_tokens={input_tokens}, "
        f"output_tokens={output_tokens}, "
        f"total_tokens={total_tokens}, "
        f"stop_reason={reason}"
    )
