"""Translate the shared JSON schemas into each vendor's tool contract."""

def _gemini_compatible_schema(value):
    """Gemini function parameters accept a subset of JSON Schema.

    In particular, the current Gemini API rejects JSON Schema's
    ``additionalProperties`` field. Strip that keyword recursively while
    keeping the shared schema unchanged for providers that support it.
    """
    if isinstance(value, dict):
        return {
            key: _gemini_compatible_schema(item)
            for key, item in value.items()
            if key != "additionalProperties"
        }
    if isinstance(value, list):
        return [_gemini_compatible_schema(item) for item in value]
    return value


def openai_tool_schemas(shared_tools):
    return [{
        "type": "function",
        "function": {
            "name": tool["name"],
            "description": tool["description"],
            "parameters": tool["parameters"],
            "strict": False,
        },
    } for tool in shared_tools]


def anthropic_tool_schemas(shared_tools):
    return [{
        "name": tool["name"],
        "description": tool["description"],
        "input_schema": tool["parameters"],
    } for tool in shared_tools]


def gemini_tool_schemas(shared_tools):
    return [{
        "name": tool["name"],
        "description": tool["description"],
        "parameters": _gemini_compatible_schema(tool["parameters"]),
    } for tool in shared_tools]
