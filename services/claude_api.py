import json
import os

import anthropic

from services.tools.tool_executor import execute_tool, get_claude_tools


def generate_claude_answer(prompt):
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY가 설정되지 않았습니다.")

    model = os.getenv("CLAUDE_MODEL", "claude-haiku-5-5")
    client = anthropic.Anthropic(api_key=api_key)
    messages = [{"role": "user", "content": prompt}]

    for _ in range(5):
        response = client.messages.create(
            model=model,
            max_tokens=1024,
            messages=messages,
            tools=get_claude_tools(),
        )

        tool_calls = [
            block for block in response.content
            if block.type == "tool_use"
        ]

        if not tool_calls:
            answer = "\n".join(
                block.text for block in response.content
                if block.type == "text"
            )
            return answer, model

        messages.append({
            "role": "assistant",
            "content": response.content,
        })

        results = []
        for tool in tool_calls:
            try:
                result = execute_tool(tool.name, tool.input)
            except (TypeError, ValueError) as error:
                result = {"error": str(error)}

            results.append({
                "type": "tool_result",
                "tool_use_id": tool.id,
                "content": json.dumps(result, ensure_ascii=False),
            })

        messages.append({"role": "user", "content": results})

    raise RuntimeError("도구 호출 횟수 제한을 초과했습니다.")