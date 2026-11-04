import json
import os

from openai import OpenAI

from services.tools.tool_executor import execute_tool


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_world_time",
            "description": "특정 지역의 현재 날짜와 시간을 조회합니다. IANA 시간대 이름을 사용합니다.",
            "parameters": {
                "type": "object",
                "properties": {
                    "timezone_name": {
                        "type": "string",
                        "description": "예: Asia/Seoul, America/New_York",
                    }
                },
                "required": ["timezone_name"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "도시의 현재 날씨를 조회합니다.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": "조회할 도시의 영문 이름",
                    }
                },
                "required": ["city"],
                "additionalProperties": False,
            },
        },
    },
]


def generate_openai_answer(prompt):
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY가 설정되지 않았습니다.")

    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    client = OpenAI(api_key=api_key)
    messages = [{"role": "user", "content": prompt}]

    for _ in range(5):
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
        )

        message = response.choices[0].message
        messages.append(message)

        if not message.tool_calls:
            return message.content, model

        for tool_call in message.tool_calls:
            try:
                arguments = json.loads(tool_call.function.arguments)
                result = execute_tool(tool_call.function.name, arguments)
            except (ValueError, TypeError) as error:
                result = {"error": str(error)}

            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps(result, ensure_ascii=False),
            })

    raise RuntimeError("도구 호출 횟수 제한을 초과했습니다.")