"""Anthropic adapter: Claude tool_use/tool_result format, shared executor."""
import json
import os

import anthropic

from services.provider_tool_schemas import anthropic_tool_schemas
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



def generate_claude_answer(history, message, attachment=None, user_id=None, conversation_id=None):
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY가 설정되지 않았습니다.")
    # Claude 3.5 Sonnet has been retired; use Anthropic's recommended active
    # replacement. Deployments can still override this with CLAUDE_MODEL.
    model = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
    attachment_text = attachment.get("text", "") if attachment else ""
    shared_tools = available_tools(attachment_text or None, provider="claude")
    tools = anthropic_tool_schemas(shared_tools)
    messages = list(history)
    output_budget = get_output_budget(message, attachment)
    if output_budget >= 2048:
        output_budget *= 2
    current_content = [{"type": "text", "text": message or "첨부파일을 분석해 주세요."}]
    if attachment_text:
        current_content.append({"type": "text", "text": f"[첨부파일: {attachment['name']}]\n{attachment_text}"})
    if attachment and attachment.get("mime_type", "").startswith("image/") and attachment.get("base64"):
        current_content.append({
            "type": "image",
            "source": {"type": "base64", "media_type": attachment["mime_type"], "data": attachment["base64"]},
        })
    elif attachment and attachment.get("mime_type") == "application/pdf" and attachment.get("base64"):
        current_content.append({
            "type": "document",
            "source": {"type": "base64", "media_type": "application/pdf", "data": attachment["base64"]},
        })
    messages.append({"role": "user", "content": current_content})
    context = {"user_id": user_id, "conversation_id": conversation_id, "provider": "claude",
               "file_text": attachment_text, "generated_assets": []}
    client = anthropic.Anthropic(api_key=api_key)

    used_tokens = 0

    for round_index in range(MAX_TOOL_ROUNDS + 1):
        response = client.messages.create(
            model=model,
            max_tokens=output_budget,
            system=SYSTEM_PROMPT + ANSWER_POLICY,
            messages=messages, tools=tools or [],
        )
        usage = response.usage
        input_tokens = usage.input_tokens
        output_tokens = usage.output_tokens
        cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
        cache_write = getattr(usage, "cache_creation_input_tokens", 0) or 0
        total_tokens = input_tokens + output_tokens + cache_read + cache_write
        used_tokens += total_tokens

        log_usage(
            "Claude", output_budget,
            input_tokens + cache_read + cache_write,
            output_tokens,
            total_tokens,
            response.stop_reason
        )

        calls = [block for block in response.content if getattr(block, "type", None) == "tool_use"]
        if not calls:
            text = "\n".join(block.text for block in response.content if getattr(block, "type", None) == "text")
            return text, model, context["generated_assets"], response.stop_reason == "max_tokens", used_tokens
        if round_index >= MAX_TOOL_ROUNDS:
            break
        messages.append({"role": "assistant", "content": response.content})
        results = []
        for call in calls:
            result = execute_tool(call.name, call.input or {}, context)
            results.append({
                "type": "tool_result",
                "tool_use_id": call.id,
                "content": json.dumps(result, ensure_ascii=False)[:9000],
            })
        messages.append({"role": "user", "content": results})
    return "도구를 여러 번 호출해 응답을 마무리하지 못했습니다. 질문을 조금 나누어 다시 시도해 주세요.", model, context["generated_assets"], False, used_tokens
