def get_output_budget(message, attachment=None):
    text = (message or "").strip().lower()

    complex_words = (
        "\uCF54\uB4DC", "\uBD84\uC11D",
        "\uC124\uACC4", "\uAD6C\uD604",
        "\uBCF4\uACE0\uC11C", "\uC804\uCCB4",
        "code", "analysis", "architecture",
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

    if len(text) <= 30:
        return 512

    return 1024


ANSWER_POLICY = (
    " Answer simple questions in 1-3 sentences. "
    "Match detail to the user's request. "
    "Avoid repetition and unnecessary examples. "
    "Use fenced Markdown blocks for code. "
    "Use relevant memory without repeating unrelated history."
)


def log_usage(provider, budget, input_tokens, output_tokens, total_tokens, reason):
    print(
        f"[{provider}] budget={budget}, "
        f"input_tokens={input_tokens}, "
        f"output_tokens={output_tokens}, "
        f"total_tokens={total_tokens}, "
        f"stop_reason={reason}"
    )
