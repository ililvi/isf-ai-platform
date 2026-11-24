"""Gemini adapter: function_declarations/function_response, shared executor."""
import os

from flask import session
from google import genai
from google.genai import types

from services.provider_tool_schemas import gemini_tool_schemas
from services.tool_registry import available_tools, execute_tool

from services.token_optimizer import get_output_budget, ANSWER_POLICY, log_usage

MAX_TOOL_ROUNDS = 4
SYSTEM_PROMPT = (
    "당신은 ISF AI Platform의 assistant입니다. 최신 정보, 계산, 과거 대화, "
    "파일 내용이 필요할 때 제공된 도구를 선택하세요. 사용자가 이미지를 "
    "생성하거나 그려 달라고 하면 generate_image 도구를 호출하세요. 도구가 "
    "실패하면 이미지가 생성됐다고 말하지 말고 실패 사실을 설명하세요. "
    "도구 결과에 없는 사실을 만들지 말고, 검색 결과를 사용하면 출처 URL을 "
    "답변에 표시하세요."
)


def generate_gemini_answer(history, message, attachment=None, user_id=None, conversation_id=None):
    user_api_key = session.get("api_key")
    api_key = user_api_key or os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY가 설정되지 않았습니다.")
    client = genai.Client(api_key=api_key)
    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    attachment_text = attachment.get("text", "") if attachment else ""
    shared_tools = available_tools(attachment_text or None, provider="gemini", gemini_api_key=api_key)
    declarations = gemini_tool_schemas(shared_tools)
    tool = types.Tool(function_declarations=declarations) if declarations else None
    output_budget = get_output_budget(message, attachment)
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT + ANSWER_POLICY,
        max_output_tokens=output_budget,
        tools=[tool] if tool else None,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )
    contents = []
    for item in history:
        role = "model" if item.get("role") == "assistant" else "user"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=item.get("content", ""))]))
    parts = []
    if message:
        parts.append(types.Part.from_text(text=message))
    if attachment_text:
        parts.append(types.Part.from_text(text=f"[첨부파일: {attachment['name']}]\n{attachment_text}"))
    if attachment and attachment.get("bytes") and (
        attachment.get("mime_type", "").startswith("image/") or attachment.get("mime_type") == "application/pdf"
    ):
        parts.append(types.Part.from_bytes(data=attachment["bytes"], mime_type=attachment["mime_type"]))
    if not parts:
        parts.append(types.Part.from_text(text="첨부파일을 분석해 주세요."))
    contents.append(types.Content(role="user", parts=parts))
    context = {"user_id": user_id, "conversation_id": conversation_id, "provider": "gemini",
               "gemini_api_key": api_key, "file_text": attachment_text, "generated_assets": []}

    used_tokens = 0

    for round_index in range(MAX_TOOL_ROUNDS + 1):
        response = client.models.generate_content(model=model, contents=contents, config=config)
        usage = response.usage_metadata
        finish = response.candidates[0].finish_reason if response.candidates else None
        reason = getattr(finish, "name", str(finish))

        if usage:
            total_tokens = usage.total_token_count or 0
            used_tokens += total_tokens

            log_usage(
                "Gemini", output_budget,
                usage.prompt_token_count or 0,
                usage.candidates_token_count or 0,
                total_tokens,
                reason
            )

        calls = list(response.function_calls or [])
        if not calls:
            return response.text or "", model, context["generated_assets"], reason == "MAX_TOKENS", used_tokens
        if round_index >= MAX_TOOL_ROUNDS:
            break
        candidate_content = response.candidates[0].content
        contents.append(candidate_content)
        function_responses = []
        for call in calls:
            result = execute_tool(call.name, dict(call.args or {}), context)
            function_responses.append(types.Part.from_function_response(name=call.name, response=result))
        contents.append(types.Content(role="user", parts=function_responses))
    return "도구를 여러 번 호출해 응답을 마무리하지 못했습니다. 질문을 조금 나누어 다시 시도해 주세요.", model, context["generated_assets"], False, used_tokens
