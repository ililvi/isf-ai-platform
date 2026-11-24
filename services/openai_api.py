"""OpenAI adapter: OpenAI tool-call wire format, shared local tool executor."""
import json
import os

from openai import OpenAI

from services.provider_tool_schemas import openai_tool_schemas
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


def _user_content(message, attachment):
    text = message or "첨부파일을 분석해 주세요."
    if attachment and attachment.get("text"):
        text += f"\n\n[첨부파일: {attachment['name']}]\n{attachment['text']}"
    if attachment and attachment.get("mime_type", "").startswith("image/") and attachment.get("data_url"):
        return [
            {"type": "text", "text": text},
            {"type": "image_url", "image_url": {"url": attachment["data_url"]}},
        ]
    return text


def generate_openai_answer(history, message, attachment=None, user_id=None, conversation_id=None):
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY가 설정되지 않았습니다.")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    shared_tools = available_tools(attachment.get("text") if attachment else None, provider="gpt")
    tools = openai_tool_schemas(shared_tools)
    output_budget = get_output_budget(message, attachment)
    reasoning_options = {}

    if model == "gpt-5-nano" or model.startswith("gpt-5-nano-"):
        reasoning_options["reasoning_effort"] = (
            "minimal" if output_budget <= 1024 else "low"
        )
        output_budget = max(2048, output_budget * 2)
    messages = [{"role": "system", "content": SYSTEM_PROMPT + ANSWER_POLICY}]
    for item in history:
        if item.get("role") in {"user", "assistant"}:
            messages.append({"role": item["role"], "content": item.get("content", "")})
    messages.append({"role": "user", "content": _user_content(message, attachment)})
    tool_context = {
        "user_id": user_id,
        "conversation_id": conversation_id,
        "provider": "gpt",
        "file_text": attachment.get("text", "") if attachment else "",
        "generated_assets": [],
    }
    client = OpenAI(api_key=api_key)

    used_tokens = 0

    for round_index in range(MAX_TOOL_ROUNDS + 1):
        response = client.chat.completions.create(
            model=model,
            max_completion_tokens=output_budget,
            **reasoning_options,
            messages=messages,
            tools=tools or None,
            tool_choice="auto" if tools else None,
        )
        usage = response.usage
        reason = response.choices[0].finish_reason

        if usage:
            used_tokens += usage.total_tokens
            log_usage(
                "GPT", output_budget,
                usage.prompt_tokens,
                usage.completion_tokens,
                usage.total_tokens,
                reason
            )

        answer_message = response.choices[0].message
        calls = answer_message.tool_calls or []
        if not calls:
            return answer_message.content or "", model, tool_context["generated_assets"], reason == "length", used_tokens
        if round_index >= MAX_TOOL_ROUNDS:
            break

        messages.append(answer_message.model_dump(exclude_none=True))
        for call in calls:
            try:
                arguments = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                arguments = {}
            result = execute_tool(call.function.name, arguments, tool_context)
            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": json.dumps(result, ensure_ascii=False)[:9000],
            })
    return "도구를 여러 번 호출해 응답을 마무리하지 못했습니다. 질문을 조금 나누어 다시 시도해 주세요.", model, tool_context["generated_assets"], False, used_tokens
