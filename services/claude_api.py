"""Anthropic Claude 채팅 API 호출."""
import os
import anthropic


def generate_claude_answer(prompt):
    api_key = os.getenv('ANTHROPIC_API_KEY')
    if not api_key:
        raise RuntimeError('ANTHROPIC_API_KEY가 설정되지 않았습니다.')
    model = os.getenv('CLAUDE_MODEL', 'claude-3-5-sonnet-20241022')
    response = anthropic.Anthropic(api_key=api_key).messages.create(
        model=model, max_tokens=1024,
        messages=[{'role': 'user', 'content': prompt}]
    )
    return response.content[0].text, model
