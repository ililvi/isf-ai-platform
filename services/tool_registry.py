"""Shared application tools exposed through provider-specific schemas.

Only tools with an implementation and required configuration are advertised to
models. High-impact integrations and arbitrary code/browser control stay gated.
"""
import ast
import ipaddress
import logging
import math
import os
import socket
import urllib.parse
from datetime import datetime
from html.parser import HTMLParser
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests

logger = logging.getLogger(__name__)


def _tool(name, description, properties, required=()):
    return {
        "name": name,
        "description": description,
        "parameters": {
            "type": "object",
            "properties": properties,
            "required": list(required),
            "additionalProperties": False,
        },
    }


BASE_TOOLS = [
    _tool("get_current_time", "현재 시각을 지정한 IANA 시간대 기준으로 확인합니다.", {
        "timezone": {"type": "string", "description": "예: Asia/Seoul"},
    }, ["timezone"]),
    _tool("get_weather", "도시의 현재 날씨를 조회합니다.", {
        "location": {"type": "string", "description": "도시나 지역 이름"},
    }, ["location"]),
    _tool("convert_currency", "환율 기준으로 통화 금액을 환산합니다.", {
        "amount": {"type": "number"},
        "base": {"type": "string", "description": "ISO 4217 통화 코드"},
        "target": {"type": "string", "description": "ISO 4217 통화 코드"},
    }, ["amount", "base", "target"]),
    _tool("calculate", "안전한 사칙연산과 괄호 계산을 수행합니다.", {
        "expression": {"type": "string", "description": "수식. 예: (125 * 32) / 5"},
    }, ["expression"]),
    _tool("search_conversations", "현재 로그인 사용자의 과거 대화에서 관련 내용을 검색합니다. 의미 검색 키가 있으면 벡터 유사도 검색도 사용합니다.", {
        "query": {"type": "string"},
        "limit": {"type": "integer", "minimum": 1, "maximum": 8},
    }, ["query"]),
]

if os.getenv("TAVILY_API_KEY"):
    BASE_TOOLS.append(_tool("web_search", "최신 웹 검색 결과와 출처 URL을 조회합니다.", {
        "query": {"type": "string"},
    }, ["query"]))
BASE_TOOLS.append(_tool("read_webpage", "공개 웹페이지의 본문 텍스트를 읽습니다. URL은 공개 http/https 주소여야 합니다.", {
    "url": {"type": "string"},
}, ["url"]))

if os.getenv("GOOGLE_MAPS_API_KEY"):
    BASE_TOOLS.append(_tool("search_places", "Google Places에서 주변 장소를 검색합니다.", {
        "query": {"type": "string"},
        "location": {"type": "string", "description": "검색할 도시나 지역"},
    }, ["query", "location"]))


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript", "svg"}:
            self.skip_depth += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "svg"} and self.skip_depth:
            self.skip_depth -= 1

    def handle_data(self, data):
        if not self.skip_depth and data.strip():
            self.parts.append(data.strip())


def _safe_public_url(url):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("http 또는 https 공개 URL만 읽을 수 있습니다.")
    if parsed.username or parsed.password:
        raise ValueError("URL 인증정보는 허용되지 않습니다.")
    try:
        addresses = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
        for address in addresses:
            ip = ipaddress.ip_address(address[4][0])
            if not ip.is_global:
                raise ValueError("사설 또는 예약 IP 주소는 읽을 수 없습니다.")
    except socket.gaierror as error:
        raise ValueError("호스트를 확인할 수 없습니다.") from error
    return parsed


def _calculate(expression):
    if len(expression) > 180:
        raise ValueError("수식이 너무 깁니다.")
    tree = ast.parse(expression, mode="eval")
    binary = {
        ast.Add: lambda a, b: a + b,
        ast.Sub: lambda a, b: a - b,
        ast.Mult: lambda a, b: a * b,
        ast.Div: lambda a, b: a / b,
        ast.FloorDiv: lambda a, b: a // b,
        ast.Mod: lambda a, b: a % b,
        ast.Pow: lambda a, b: a ** b,
    }
    unary = {ast.UAdd: lambda a: +a, ast.USub: lambda a: -a}

    def visit(node):
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in binary:
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 8:
                raise ValueError("거듭제곱 지수가 허용 범위를 초과했습니다.")
            result = binary[type(node.op)](left, right)
            if not math.isfinite(float(result)) or abs(result) > 1e100:
                raise ValueError("계산 결과가 허용 범위를 초과했습니다.")
            return result
        if isinstance(node, ast.UnaryOp) and type(node.op) in unary:
            return unary[type(node.op)](visit(node.operand))
        raise ValueError("지원하지 않는 수식입니다.")
    return {"expression": expression, "result": visit(tree)}


def _get_weather(location):
    geo = requests.get("https://geocoding-api.open-meteo.com/v1/search", params={
        "name": location, "count": 1, "language": "ko", "format": "json",
    }, timeout=8)
    geo.raise_for_status()
    matches = geo.json().get("results", [])
    if not matches:
        return {"error": "지역을 찾을 수 없습니다.", "location": location}
    place = matches[0]
    weather = requests.get("https://api.open-meteo.com/v1/forecast", params={
        "latitude": place["latitude"], "longitude": place["longitude"],
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m",
        "timezone": "auto",
    }, timeout=8)
    weather.raise_for_status()
    return {"source": "https://open-meteo.com/", "location": place.get("name"),
            "country": place.get("country"), "current": weather.json().get("current")}


def _convert_currency(amount, base, target):
    base, target = base.upper(), target.upper()
    if base == target:
        return {"amount": amount, "base": base, "target": target, "converted": amount, "rate": 1}
    response = requests.get(
        f"https://api.frankfurter.dev/v1/latest/{base}",
        params={"symbols": target}, timeout=8,
    )
    response.raise_for_status()
    data = response.json()
    rate = data.get("rates", {}).get(target)
    if rate is None:
        raise ValueError("지원되지 않는 통화 코드입니다.")
    return {"source": "https://frankfurter.dev/", "date": data.get("date"), "amount": amount,
            "base": base, "target": target, "rate": rate,
            "converted": round(float(amount) * rate, 4)}


def _web_search(query):
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        raise ValueError("웹 검색을 사용하려면 TAVILY_API_KEY를 설정해야 합니다.")

    text = query.lower()
    is_news = any(word in text for word in ("뉴스", "기사", "속보", "news"))

    payload = {
        "api_key": api_key,
        "query": query,
        "max_results": 5,
        "include_answer": False,
        "include_raw_content": False,
        "search_depth": "basic",
    }

    if is_news:
        payload["topic"] = "news"
        payload["include_domains"] = [
            "yna.co.kr",
            "news.kbs.co.kr",
            "imnews.imbc.com",
            "news.sbs.co.kr",
            "ytn.co.kr",
            "news.jtbc.co.kr",
            "newsis.com",
            "news1.kr",
        ]
        payload["time_range"] = (
            "week" if any(word in text for word in ("오늘", "금일", "today", "속보"))
            else "week"
        )

    response = requests.post(
        "https://api.tavily.com/search",
        json=payload,
        timeout=15,
    )
    response.raise_for_status()
    results = response.json().get("results", [])

    if is_news and len(results) < 5:
        payload.pop("include_domains", None)
        fallback = requests.post(
            "https://api.tavily.com/search",
            json=payload,
            timeout=15,
        )
        if fallback.ok:
            seen = {item.get("url") for item in results}
            for item in fallback.json().get("results", []):
                if item.get("url") not in seen:
                    results.append(item)
                    seen.add(item.get("url"))

    return [
        {
            "title": item.get("title"),
            "url": item.get("url"),
            "published_date": item.get("published_date"),
            "content": item.get("content", "")[:1200],
        }
        for item in results[:5]
    ]


def _read_webpage(url):
    parsed = _safe_public_url(url)
    response = requests.get(url, timeout=12, headers={"User-Agent": "ISF-AI-Reader/1.0"}, allow_redirects=False)
    if response.is_redirect:
        raise ValueError("웹페이지가 다른 주소로 이동해 읽기를 중단했습니다.")
    response.raise_for_status()
    content_type = response.headers.get("Content-Type", "")
    if "text/html" not in content_type and "text/plain" not in content_type:
        raise ValueError("HTML 또는 일반 텍스트 페이지만 읽을 수 있습니다.")
    encoding = response.encoding or "utf-8"
    body = response.content[:1_000_000].decode(encoding, errors="replace")
    parser = _TextExtractor()
    parser.feed(body)
    return {"url": parsed.geturl(), "text": " ".join(parser.parts)[:9000]}


def _search_places(query, location):
    key = os.getenv("GOOGLE_MAPS_API_KEY")
    if not key:
        raise ValueError("장소 검색은 GOOGLE_MAPS_API_KEY 설정이 필요합니다.")
    response = requests.post(
        "https://places.googleapis.com/v1/places:searchText",
        headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": "places.displayName,places.formattedAddress,places.googleMapsUri"},
        json={"textQuery": f"{query} in {location}", "languageCode": "ko"}, timeout=10,
    )
    response.raise_for_status()
    return response.json().get("places", [])[:5]


def _search_conversations(query, limit, user_id):
    from extensions import db
    from models import Conversation, ConversationDocument, ConversationEmbedding

    limit = max(1, min(int(limit or 5), 8))
    matches = []
    seen = set()
    try:
        from services.embedding_service import embed_texts
        vectors = embed_texts([query])
        if vectors:
            with db.session.begin_nested():
                distance = ConversationEmbedding.embedding.cosine_distance(vectors[0])
                rows = (db.session.query(Conversation, ConversationEmbedding, distance.label("distance"))
                        .join(ConversationEmbedding, ConversationEmbedding.conversation_id == Conversation.id)
                        .filter(Conversation.user_id == user_id)
                        .order_by(distance).limit(limit * 2).all())
            for conversation, chunk, distance_value in rows:
                if conversation.id not in seen:
                    matches.append({"conversation_id": conversation.id, "title": conversation.title,
                                    "excerpt": chunk.chunk_text[:900],
                                    "similarity_distance": round(float(distance_value), 4)})
                    seen.add(conversation.id)
                if len(matches) >= limit:
                    return matches
    except Exception:
        # Keyword search remains available if vector extension/index/key is not configured.
        pass

    needle = query.casefold()
    documents = (db.session.query(Conversation, ConversationDocument)
                 .join(ConversationDocument, ConversationDocument.conversation_id == Conversation.id)
                 .filter(Conversation.user_id == user_id)
                 .order_by(Conversation.updated_at.desc()).limit(300).all())
    for conversation, document in documents:
        if conversation.id in seen:
            continue
        for message in (document.content or {}).get("messages", []):
            content = str(message.get("content", ""))
            if needle in content.casefold():
                matches.append({"conversation_id": conversation.id, "title": conversation.title,
                                "excerpt": content[:900]})
                seen.add(conversation.id)
                break
        if len(matches) >= limit:
            break
    return matches


def _get_current_time(timezone):
    try:
        now = datetime.now(ZoneInfo(timezone))
    except ZoneInfoNotFoundError as error:
        raise ValueError("유효하지 않은 IANA 시간대입니다.") from error
    return {"timezone": timezone, "datetime": now.isoformat()}


def available_tools(file_context=None, provider=None, gemini_api_key=None):
    tools = list(BASE_TOOLS)
    from services.image_generation import image_generation_available
    if image_generation_available(provider, gemini_api_key):
        tools.append(_tool("generate_image", "이미지 API로 그림을 만들고, 반환한 결과는 제목과 접근 가능한 파일 참조로 저장합니다.", {
            "title": {"type": "string", "description": "대화 목록과 검색에 사용할 짧은 이미지 제목", "maxLength": 240},
            "prompt": {"type": "string", "description": "이미지 생성 지시문", "maxLength": 12000},
        }, ["title", "prompt"]))
    if file_context:
        tools.append(_tool("search_attached_file", "현재 첨부한 파일에서 질문과 관련된 텍스트를 찾아 반환합니다.", {
            "query": {"type": "string"},
        }, ["query"]))
    return tools


def execute_tool(name, arguments, context):
    try:
        if name == "get_current_time":
            result = _get_current_time(arguments["timezone"])
        elif name == "get_weather":
            result = _get_weather(arguments["location"])
        elif name == "convert_currency":
            result = _convert_currency(arguments["amount"], arguments["base"], arguments["target"])
        elif name == "calculate":
            result = _calculate(arguments["expression"])
        elif name == "web_search":
            result = _web_search(arguments["query"])
        elif name == "read_webpage":
            result = _read_webpage(arguments["url"])
        elif name == "search_places":
            result = _search_places(arguments["query"], arguments["location"])
        elif name == "search_conversations":
            result = _search_conversations(arguments["query"], arguments.get("limit", 5), context.get("user_id"))
        elif name == "generate_image":
            if len(context.get("generated_assets", [])) >= 3:
                raise ValueError("한 번의 답변에서 생성할 수 있는 이미지는 최대 3개입니다.")
            from services.image_generation import generate_image_asset
            asset = generate_image_asset(arguments["prompt"], arguments.get("title", "생성 이미지"), context)
            context.setdefault("generated_assets", []).append(asset)
            result = {"title": asset["title"], "url": asset["url"], "mime_type": asset["mime_type"]}
        elif name == "search_attached_file":
            text = context.get("file_text", "")
            terms = [part for part in arguments["query"].split() if len(part) > 1]
            lines = [line for line in text.splitlines() if any(term.casefold() in line.casefold() for term in terms)]
            result = {"matches": "\n".join(lines[:20])[:5000] or text[:3000]}
        else:
            return {"error": f"등록되지 않은 도구입니다: {name}"}
        return result
    except Exception as error:
        if name == "generate_image":
            logger.exception("이미지 생성 도구 실행 실패")
        return {"error": str(error)[:500]}


def tool_capability_status():
    """Introspection for settings/admin diagnostics; never grants permissions."""
    from services.image_generation import image_generation_available
    return {
        "web_search": bool(os.getenv("TAVILY_API_KEY")),
        "weather_time_currency_calculator": True,
        "file_analysis": True,
        "conversation_semantic_search": bool(os.getenv("EMBEDDING_API_KEY") or os.getenv("OPENAI_API_KEY")),
        "image_generation": (
            image_generation_available("gpt")
            or image_generation_available("gemini")
            or image_generation_available("claude")
        ),
        "maps": bool(os.getenv("GOOGLE_MAPS_API_KEY")),
        "code_execution": False,
        "speech_stt_tts": bool(os.getenv("OPENAI_API_KEY")),
        "external_business_systems": False,
        "browser_computer_control": False,
        "arbitrary_code_execution": False,
        "admin_actions": False,
    }
