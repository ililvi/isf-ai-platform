import os
import base64
from flask import session
from google import genai
from google.genai import types

def generate_gemini_answer(prompt, file_info=None):
    user_api_key = session.get('api_key')
    api_key = user_api_key or os.getenv("GEMINI_API_KEY")
    current_client = genai.Client(api_key=api_key) if api_key else None
    if not current_client:
        raise RuntimeError("GEMINI_API_KEY가 설정되지 않았습니다.")
    used_model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    contents = []
    if file_info and file_info.get('data'):
        file_data_str = file_info['data']
        mime_type = file_info.get('mime_type', 'image/jpeg')

        if ',' in file_data_str:
            _, base64_str = file_data_str.split(',', 1)
        else:
            base64_str = file_data_str

        file_bytes = base64.b64decode(base64_str)
        contents.append(types.Part.from_bytes(data=file_bytes, mime_type=mime_type))
    prompt_text = prompt if prompt else "첨부된 파일의 내용을 분석하고 설명해 주세요."
    contents.append(prompt_text)
    response = current_client.models.generate_content(model=used_model, contents=contents)
    return response.text, used_model
