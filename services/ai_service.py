"""모델 선택에 따라 각 AI 제공업체 호출 파일로 연결합니다."""
from services.image_generation import check_and_generate_image
from services.openai_api import generate_openai_answer
from services.claude_api import generate_claude_answer
from services.gemini_api import generate_gemini_answer

def generate_ai_answer(provider, prompt, file_info=None):
    image = check_and_generate_image(prompt)
    if image:
        return image, 'pollinations-flux'
    if provider == 'gemini':
        return generate_gemini_answer(prompt, file_info)
    if provider == 'claude':
        return generate_claude_answer(prompt)
    return generate_openai_answer(prompt)
