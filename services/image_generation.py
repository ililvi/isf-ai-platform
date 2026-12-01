"""Provider image generation for GPT/Gemini; Claude uses its own SVG adapter."""
import base64
import logging
import os

from flask import session
from google import genai
from openai import OpenAI

from services.media_storage import store_generated_image, store_group_generated_image


def _provider_and_key(chat_provider, passed_gemini_key=None):
    # Claude image requests are handled by services.claude_svg using Claude's
    # own text model to author SVG. Never proxy Claude requests to another API.
    if str(chat_provider or "").lower() == "claude":
        return None, None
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
    if chat_provider == "gemini" and gemini_key:
        return "gemini", gemini_key
    if openai_key:
        return "openai", openai_key
    if gemini_key:
        return "gemini", gemini_key
    return None, None


def image_generation_available(chat_provider, passed_gemini_key=None):
    provider, key = _provider_and_key(chat_provider, passed_gemini_key)
    return bool(provider and key)


def generate_image_asset(prompt, title, context, on_progress=None):
    provider, api_key = _provider_and_key(context.get("provider"), context.get("gemini_api_key"))
    if not provider or not api_key:
        raise RuntimeError("이미지 생성을 사용하려면 OpenAI 또는 Gemini 이미지 API 키를 설정해야 합니다.")
    prompt = str(prompt).strip()[:12_000]
    title = str(title).strip()[:240] or "생성 이미지"

    if callable(on_progress):
        on_progress(
            "generating",
            "OpenAI 이미지 모델에 요청을 전달했어요. 모델이 이미지 생성을 마칠 때까지 기다리고 있습니다."
            if provider == "openai"
            else "Gemini 이미지 모델에 요청을 전달했어요. 모델이 이미지 생성을 마칠 때까지 기다리고 있습니다.",
        )

    if provider == "openai":
        response = OpenAI(api_key=api_key).images.generate(
            model=os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-2.5-flare"),
            prompt=prompt,
            n=1,
            size="1024x1024",
            output_format="png",
        )
        if not response.data or not response.data[0].b64_json:
            raise RuntimeError("OpenAI 이미지 API가 이미지 데이터를 반환하지 않았습니다.")
        data = response.data[0].b64_json
        image_bytes = base64.b64decode(data, validate=True)
        mime_type = "image/png"
    else:
        client = genai.Client(api_key=api_key)
        try:
            timeout_seconds = int(os.getenv("GEMINI_IMAGE_TIMEOUT_SECONDS", "180"))
        except (TypeError, ValueError):
            timeout_seconds = 180
        timeout_seconds = max(30, min(timeout_seconds, 600))

        try:
            interaction = client.interactions.create(
                model=os.getenv("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image"),
                input=prompt,
                timeout=timeout_seconds,
            )
        except Exception as error:
            error_name = type(error).__name__.lower()
            logging.getLogger(__name__).exception("Gemini 이미지 API 호출 실패")
            if "timeout" in error_name:
                raise RuntimeError(
                    f"Gemini 이미지 생성이 {timeout_seconds}초 안에 완료되지 않았습니다. "
                    "잠시 후 다시 시도하거나 네트워크 연결을 확인해 주세요."
                ) from error
            if "connection" in error_name or "connect" in error_name:
                raise RuntimeError(
                    "Gemini 이미지 서버에 연결하지 못했습니다. 프록시, DNS, VPN 또는 방화벽 설정을 확인해 주세요."
                ) from error
            raise
        output_image = getattr(interaction, "output_image", None)
        image_data = getattr(output_image, "data", None) if output_image else None
        mime_type = (getattr(output_image, "mime_type", None) or "image/png").lower() if output_image else "image/png"
        # SDK convenience property is preferred; fall back to model_output
        # steps for SDK responses that expose image parts only in the steps list.
        if not image_data:
            for step in (getattr(interaction, "steps", None) or []):
                if getattr(step, "type", None) != "model_output":
                    continue
                for part in (getattr(step, "content", None) or []):
                    if getattr(part, "type", None) == "image" and getattr(part, "data", None):
                        image_data = part.data
                        mime_type = (getattr(part, "mime_type", None) or "image/png").lower()
                        break
                if image_data:
                    break
        if not image_data:
            raise RuntimeError("Gemini 이미지 API가 이미지 결과를 반환하지 않았습니다.")
        image_bytes = base64.b64decode(image_data, validate=True)

    if callable(on_progress):
        on_progress("saving", "이미지 응답을 받았어요. 대화에 표시할 이미지 파일을 저장하고 있습니다.")

    if context.get("group_id"):
        asset = store_group_generated_image(
            context["group_id"], title, image_bytes, mime_type=mime_type,
            user_id=context.get("user_id"),
        )
    else:
        asset = store_generated_image(
            context["conversation_id"], title, image_bytes, mime_type=mime_type
        )
    asset["provider"] = provider
    return asset


def generate_provider_image_asset(prompt, title, context):
    """Use Claude-authored SVG for Claude; provider image APIs for GPT/Gemini."""
    on_progress = context.get("on_progress")
    if str(context.get("provider") or "").lower() == "claude":
        from services.claude_svg import generate_claude_svg_asset
        if callable(on_progress):
            on_progress("connecting", "Claude 이미지 생성 요청을 준비하고 있습니다.")
        return generate_claude_svg_asset(
            prompt,
            title,
            context,
            on_progress=on_progress,
            on_preview=context.get("on_preview"),
        )
    if callable(on_progress):
        on_progress("connecting", "이미지 생성 서버에 연결하고 요청을 전달하고 있습니다.")
    return generate_image_asset(prompt, title, context, on_progress=on_progress)
