from services.tools.time_tool import get_world_time
from services.tools.weather_tool import get_weather


TOOLS = {
    "get_world_time": get_world_time,
    "get_weather": get_weather,
}


def execute_tool(name, arguments):
    if name not in TOOLS:
        return {"error": f"지원하지 않는 도구입니다: {name}"}

    return TOOLS[name](**arguments)


def get_claude_tools():
    from services.openai_api import TOOLS as openai_tools

    return [
        {
            "name": tool["function"]["name"],
            "description": tool["function"]["description"],
            "input_schema": tool["function"]["parameters"],
        }
        for tool in openai_tools
    ]