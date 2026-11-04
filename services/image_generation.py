"""Generate images through configured provider APIs and store them privately."""
import base64
import hashlib
import os

from flask import session
from google import genai
from openai import OpenAI

from services.media_storage import store_generated_image


def _provider_and_key(chat_provider, passed_gemini_key=None):
    configured = os.getenv("IMAGE_PROVIDER", "auto").strip().lower()
    openai_key = os.getenv("OPENAI_API_KEY")
    gemini_key = passed_gemini_key or session.get("api_key") or os.getenv("GEMINI_API_KEY")

    if configured == "openai":
        return ("openai", openai_key) if openai_key else (None, None)
    if configured == "gemini":
        return ("gemini", gemini_key) if gemini_key else (None, None)
    if configured != "auto":
        return None, None
    if chat_provider == "gpt" and openai_key:
        return "openai", openai_key
    # Claude has no native image-generation endpoint. Prefer Gemini in auto
    # mode when a Claude chat requests an image instead of silently routing it
    # through OpenAI just because an OpenAI chat key is configured.
    if chat_provider in {"gemini", "claude"} and gemini_key:
        return "gemini", gemini_key
    if openai_key:
        return "openai", openai_key
    if gemini_key:
        return "gemini", gemini_key
    return None, None


def image_generation_available(chat_provider, passed_gemini_key=None):
    provider, key = _provider_and_key(chat_provider, passed_gemini_key)
    return bool(provider and key)


def generate_image_asset(prompt, title, context):
    provider, api_key = _provider_and_key(context.get("provider"), context.get("gemini_api_key"))
    if not provider or not api_key:
        raise RuntimeError("이미지 생성을 사용하려면 OpenAI 또는 Gemini 이미지 API 키를 설정해야 합니다.")
    prompt = str(prompt).strip()[:12_000]
    title = str(title).strip()[:240] or "생성 이미지"

    if provider == "openai":
        safety_id = hashlib.sha256(str(context.get("user_id", "anonymous")).encode("utf-8")).hexdigest()[:32]
        response = OpenAI(api_key=api_key).images.generate(
            model=os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-2.5-flare"),
            prompt=prompt,
            n=1,
            size="1024x1024",
            output_format="png",
            safety_identifier=safety_id,
        )
        if not response.data or not response.data[0].b64_json:
            raise RuntimeError("OpenAI 이미지 API가 이미지 데이터를 반환하지 않았습니다.")
        data = response.data[0].b64_json
        image_bytes = base64.b64decode(data, validate=True)
        mime_type = "image/png"
    else:
        client = genai.Client(api_key=api_key)
        interaction = client.interactions.create(
            model=os.getenv("GEMINI_IMAGE_MODEL", "gemini-nano-banana-2.1"),
            input=prompt,
            response_format={"type": "image", "mime_type": "image/png", "aspect_ratio": "1:1", "image_size": "1K"},
        )
        output_image = getattr(interaction, "output_image", None)
        image_data = getattr(output_image, "data", None) if output_image else None
        if not image_data:
            raise RuntimeError("Gemini 이미지 API가 이미지 결과를 반환하지 않았습니다.")
        image_bytes = base64.b64decode(image_data, validate=True)
        mime_type = (getattr(output_image, "mime_type", None) or "image/png").lower()

    asset = store_generated_image(
        context["conversation_id"], title, image_bytes, mime_type=mime_type
    )
    asset["provider"] = provider
    return asset
