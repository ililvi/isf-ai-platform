import os
import urllib.parse
from flask import session
from google import genai

gemini_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY")) if os.getenv("GEMINI_API_KEY") else None

def translate_prompt_to_english(prompt):
    clean_p = prompt
    triggers = ["그림 그려줘", "그림 그려", "이미지 그려줘", "이미지 그려", "이미지 만들어줘", "이미지 만들어", "그려줘", "만들어줘", "draw a", "create an image of", "generate image"]
    for t in triggers:
        clean_p = clean_p.replace(t, "").strip()
    
    if not clean_p:
        clean_p = "a beautiful high quality art"

    ko_dict = {
        "고양이": "cute cat", "강아지": "cute puppy", "개": "dog", "우주": "space cosmos",
        "바다": "ocean", "풍경": "landscape", "도시": "city", "공룡": "dinosaur",
        "로봇": "robot", "자동차": "car", "하늘": "sky", "꽃": "flower", "나무": "tree"
    }

    try:
        user_api_key = session.get('api_key')
        client = genai.Client(api_key=user_api_key) if user_api_key else gemini_client
        
        if client:
            used_model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
            res = client.models.generate_content(
                model=used_model,
                contents=f"Translate this prompt into a simple English image generation prompt. Output ONLY the English translation: '{clean_p}'"
            )
            if res and res.text:
                return res.text.strip()
    except Exception as e:
        print(f"[경고] Gemini 프롬프트 번역 실패, 기본 사전 치환으로 진행: {e}")

    translated_p = clean_p
    for ko, en in ko_dict.items():
        translated_p = translated_p.replace(ko, en)

    return translated_p


def check_and_generate_image(prompt):
    image_triggers = ["그림 그려", "이미지 그려", "이미지 만들어", "그림 만들어", "그려줘", "만들어줘", "draw a", "create an image of", "generate image"]
    
    if any(trigger in prompt.lower() for trigger in image_triggers):
        try:
            # 상단에 선언된 번역 함수 호출
            english_prompt = translate_prompt_to_english(prompt)
            print(f"[Image Prompt Converted]: {prompt} -> {english_prompt}")

            encoded_prompt = urllib.parse.quote(english_prompt)
            image_url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1024&height=1024&nologo=true&enhance=true"
            
            return f"요청하신 이미지를 생성했습니다!\n\n![생성된 이미지]({image_url})"
        except Exception as e:
            print(f"이미지 URL 생성 중 오류: {e}")
            return None
        
    return None

