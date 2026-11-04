import os
import base64

from flask import session
from google import genai
from google.genai import types

from services.tools.tool_executor import execute_tool


def generate_gemini_answer(prompt, file_info=None):
    api_key = session.get("api_key") or os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY가 설정되지 않았습니다.")

    client = genai.Client(api_key=api_key)
    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    contents = []

    if file_info and file_info.get("data"):
        file_data_str = file_info["data"]
        mime_type = file_info.get("mime_type", "image/jpeg")
        file_bytes = base64.b64decode(file_data_str.split(",", 1)[-1])
        contents.append(
            types.Part.from_bytes(data=file_bytes, mime_type=mime_type)
        )

    contents.append(
        prompt or "첨부된 파일의 내용을 분석하고 설명해 주세요."
    )

    tools = [
        types.FunctionDeclaration(
            name="get_world_time",
            description="특정 지역의 현재 시간을 조회합니다.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "timezone_name": {
                        "type": "STRING",
                        "description": "IANA 시간대 이름. 예: Asia/Seoul",
                    }
                },
                "required": ["timezone_name"],
            },
        ),
        types.FunctionDeclaration(
            name="get_weather",
            description="도시의 현재 날씨를 조회합니다.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "city": {
                        "type": "STRING",
                        "description": "도시의 영문 이름. 예: Seoul",
                    }
                },
                "required": ["city"],
            },
        ),
    ]

    config = types.GenerateContentConfig(
        tools=[types.Tool(function_declarations=tools)],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(
            disable=True
        ),
    )

    for _ in range(5):
        response = client.models.generate_content(
            model=model,
            contents=contents,
            config=config,
        )

        if not response.function_calls:
            return response.text, model

        contents.append(response.candidates[0].content)

        results = []
        for call in response.function_calls:
            try:
                result = execute_tool(call.name, dict(call.args))
            except (TypeError, ValueError) as error:
                result = {"error": str(error)}

            results.append(
                types.Part.from_function_response(
                    name=call.name,
                    response={"result": result},
                )
            )

        contents.append(types.Content(role="user", parts=results))

    raise RuntimeError("도구 호출 횟수 제한을 초과했습니다.")