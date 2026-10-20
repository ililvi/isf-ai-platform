"""OpenAI 채팅 API 호출."""
import os
from openai import OpenAI


def generate_openai_answer(prompt):
    api_key = os.getenv('OPENAI_API_KEY')
    if not api_key:
        raise RuntimeError('OPENAI_API_KEY가 설정되지 않았습니다.')
    model = os.getenv('OPENAI_MODEL', 'gpt-4o-mini')
    response = OpenAI(api_key=api_key).chat.completions.create(
        model=model, messages=[{'role': 'user', 'content': prompt}]
    )
    return response.choices[0].message.content, model
