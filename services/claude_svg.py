"""Claude-native vector image creation using Claude text output as SVG.

No OpenAI or Gemini image-generation endpoint is called from this module.
Claude writes a constrained SVG document; the application validates and stores
it as an image/svg+xml attachment so the browser can preview it directly.
"""
from __future__ import annotations

import copy
import os
import re
import time
import xml.etree.ElementTree as ET

import anthropic

from services.media_storage import store_generated_file, store_group_generated_file
from services.token_optimizer import log_usage

SVG_NS = "http://www.w3.org/2000/svg"
MAX_SVG_CHARS = 220_000
MAX_SVG_ELEMENTS = 2_500

_ALLOWED_TAGS = {
    "svg", "g", "defs", "title", "desc", "path", "rect", "circle",
    "ellipse", "line", "polyline", "polygon", "text", "tspan",
    "linearGradient", "radialGradient", "stop", "clipPath", "mask",
}
_ALLOWED_ATTRS = {
    "xmlns", "width", "height", "viewBox", "version", "preserveAspectRatio",
    "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry",
    "d", "points", "fill", "fill-opacity", "fill-rule", "stroke",
    "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-dasharray",
    "stroke-dashoffset", "opacity", "transform", "id", "offset", "stop-color",
    "stop-opacity", "gradientUnits", "gradientTransform", "clip-path", "mask",
    "font-family", "font-size", "font-weight", "font-style", "text-anchor",
    "dominant-baseline", "letter-spacing", "vector-effect", "xml:space",
}
_LOCAL_URL = re.compile(r"url\(\s*#([A-Za-z_][A-Za-z0-9_.:-]{0,100})\s*\)")
_EXTERNAL_REFERENCE = re.compile(
    r"(?:https?:|file:|javascript:|data:|//|@import|expression\s*\()",
    re.IGNORECASE,
)

SYSTEM_PROMPT = """You are a vector illustrator. Create a polished, attractive illustration as a SINGLE self-contained SVG document.
Return ONLY raw SVG XML beginning with <svg and ending with </svg>. Do not use Markdown fences or explanations.
Use a 1024 by 1024 viewBox unless the user asks for a different aspect ratio. Use clear composition, layered shapes, intentional colors, gradients and carefully drawn paths. Include readable text only when requested.
Safety/compatibility constraints: use only svg, g, defs, title, desc, path, rect, circle, ellipse, line, polyline, polygon, text, tspan, linearGradient, radialGradient, stop, clipPath and mask elements. Do not use script, style, foreignObject, image, href, external URLs, embedded data, animation, event handlers or CSS. Use presentation attributes such as fill and stroke instead of style. Gradient and clip references must be local fragments such as url(#gradient1). Keep the SVG self-contained and under 180 KB.
"""



class ProgressiveSvgPreview:
    """Build safe, well-formed preview snapshots from Claude's partial SVG stream.

    XMLPullParser keeps incomplete tags buffered. ElementTree can serialize the
    currently available tree with closing tags, after which the normal SVG
    sanitizer applies the same allow-list used for the final downloadable file.
    """

    def __init__(self):
        self.parser = ET.XMLPullParser(events=("start", "end"))
        self.pending = ""
        self.started = False
        self.root = None
        self.failed = False
        self.last_emit_at = 0.0
        self.last_emit_size = 0
        self.preview_count = 0

    def feed(self, text: str):
        if self.failed or not text:
            return None

        chunk = str(text)
        scan_text = (self.pending + chunk).lower()
        if "<!doctype" in scan_text or "<!entity" in scan_text:
            self.failed = True
            return None
        if not self.started:
            self.pending += chunk
            start = self.pending.lower().find("<svg")
            if start < 0:
                # Retain only a short suffix while waiting for a split <svg token.
                self.pending = self.pending[-32:]
                return None
            chunk = self.pending[start:]
            self.pending = ""
            self.started = True

        try:
            self.parser.feed(chunk)
            for event, element in self.parser.read_events():
                if event == "start" and self.root is None:
                    if _local_name(element.tag) != "svg":
                        self.failed = True
                        return None
                    self.root = element
        except (ET.ParseError, ValueError):
            self.failed = True
            return None

        if self.root is None:
            return None

        if sum(1 for _ in self.root.iter()) < 2 or self.preview_count >= 24:
            return None

        now = time.monotonic()
        try:
            ET.register_namespace("", SVG_NS)
            snapshot = ET.tostring(copy.deepcopy(self.root), encoding="utf-8")
            safe_snapshot = sanitize_svg(snapshot.decode("utf-8"))
        except (ValueError, ET.ParseError, UnicodeDecodeError):
            return None

        size = len(safe_snapshot)
        if size <= self.last_emit_size:
            return None
        # Avoid flooding the browser with nearly identical SVG snapshots.
        if self.last_emit_size and now - self.last_emit_at < 0.45 and size - self.last_emit_size < 500:
            return None

        self.last_emit_at = now
        self.last_emit_size = size
        self.preview_count += 1
        return safe_snapshot

def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def sanitize_svg(svg_text: str) -> bytes:
    """Parse and whitelist SVG structure; reject active/external content."""
    raw = str(svg_text or "").strip().lstrip("\ufeff")
    raw = re.sub(r"^```(?:svg|xml)?\s*", "", raw, flags=re.IGNORECASE)
    raw = re.sub(r"\s*```\s*$", "", raw)

    start = raw.lower().find("<svg")
    end = raw.lower().rfind("</svg>")
    if start < 0 or end < start:
        raise ValueError("Claude가 유효한 SVG 문서를 반환하지 않았습니다.")
    raw = raw[start:end + len("</svg>")]
    if len(raw) > MAX_SVG_CHARS:
        raise ValueError("생성된 SVG가 허용 크기를 초과했습니다.")
    if "<!doctype" in raw.lower() or "<!entity" in raw.lower():
        raise ValueError("SVG 문서 형식이 안전하지 않아 저장할 수 없습니다.")

    try:
        root = ET.fromstring(raw)
    except ET.ParseError as error:
        raise ValueError("Claude가 반환한 SVG XML을 해석할 수 없습니다.") from error

    if _local_name(root.tag) != "svg":
        raise ValueError("SVG 루트 요소가 올바르지 않습니다.")

    count = 0
    for element in root.iter():
        count += 1
        if count > MAX_SVG_ELEMENTS:
            raise ValueError("SVG 요소가 너무 많아 저장할 수 없습니다.")

        tag = _local_name(element.tag)
        if tag not in _ALLOWED_TAGS:
            raise ValueError(f"SVG에서 허용되지 않는 요소가 포함되어 있습니다: {tag}")

        for attr_name, attr_value in list(element.attrib.items()):
            attr = _local_name(attr_name)
            value = str(attr_value or "").strip()
            if attr_name.startswith("on") or attr.lower().startswith("on"):
                raise ValueError("SVG 이벤트 핸들러는 허용되지 않습니다.")
            if attr not in _ALLOWED_ATTRS:
                raise ValueError(f"SVG에서 허용되지 않는 속성이 포함되어 있습니다: {attr}")
            if _EXTERNAL_REFERENCE.search(value):
                raise ValueError("SVG의 외부 리소스 참조는 허용되지 않습니다.")
            # The only permitted url() form is an in-document fragment reference.
            if "url(" in value.lower():
                cleaned = _LOCAL_URL.sub("", value)
                if "url(" in cleaned.lower():
                    raise ValueError("SVG는 문서 내부의 그라데이션/클립 참조만 사용할 수 있습니다.")
            if len(value) > 60_000:
                raise ValueError("SVG 속성 값이 너무 깁니다.")

        if element.text and len(element.text) > 20_000:
            raise ValueError("SVG 텍스트가 너무 깁니다.")

    # Preserve a correct default SVG namespace without serializing duplicate xmlns attributes.
    ET.register_namespace("", SVG_NS)
    if not root.tag.startswith("{"):
        root.set("xmlns", SVG_NS)
    if not root.get("viewBox"):
        root.set("viewBox", "0 0 1024 1024")
    if not root.get("width"):
        root.set("width", "1024")
    if not root.get("height"):
        root.set("height", "1024")

    serialized = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    if len(serialized) > 220_000:
        raise ValueError("정리된 SVG 파일이 허용 크기를 초과했습니다.")
    return serialized


def generate_claude_svg_asset(
    prompt: str,
    title: str,
    context: dict,
    on_progress=None,
    on_preview=None,
) -> dict:
    """Ask Claude to draw an SVG and stream sanitized partial previews.

    Claude's text stream is parsed incrementally. Only SVG snapshots that pass
    the same strict sanitizer as the final asset are sent to the browser.
    """
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("Claude SVG 이미지 생성을 사용하려면 ANTHROPIC_API_KEY가 필요합니다.")

    prompt = str(prompt or "").strip()
    if not prompt:
        raise ValueError("만들 이미지에 대한 설명을 입력해 주세요.")
    if len(prompt) > 12_000:
        raise ValueError("이미지 설명은 12,000자 이하로 입력해 주세요.")

    model = os.getenv("CLAUDE_SVG_MODEL") or os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
    client = anthropic.Anthropic(api_key=api_key)
    progressive_preview = ProgressiveSvgPreview()

    if callable(on_progress):
        on_progress(
            "streaming",
            "Claude가 SVG 그림 요소를 작성하고 있습니다. 완성되는 도형부터 미리보기에 반영합니다.",
        )

    request = {
        "model": model,
        "max_tokens": int(os.getenv("CLAUDE_SVG_MAX_TOKENS", "7000")),
        "system": SYSTEM_PROMPT,
        "messages": [{
            "role": "user",
            "content": (
                "Create the SVG illustration for this request. "
                "Make it visually complete and detailed while following every SVG constraint.\n\n"
                f"User request: {prompt}"
            ),
        }],
    }

    # The Anthropic Messages streaming API emits text deltas while Claude is
    # composing the SVG, rather than waiting for the complete response.
    with client.messages.stream(**request) as stream:
        for text_delta in stream.text_stream:
            if callable(on_preview):
                preview_bytes = progressive_preview.feed(text_delta)
                if preview_bytes:
                    on_preview(preview_bytes)
        response = stream.get_final_message()

    svg_text = "\n".join(
        block.text for block in response.content
        if getattr(block, "type", None) == "text"
    )
    svg_bytes = sanitize_svg(svg_text)

    if callable(on_progress):
        on_progress("saving", "Claude의 그림이 완성됐어요. 최종 이미지를 안전하게 정리하고 저장하고 있습니다.")

    usage = response.usage
    input_tokens = int(getattr(usage, "input_tokens", 0) or 0)
    output_tokens = int(getattr(usage, "output_tokens", 0) or 0)
    cache_read = int(getattr(usage, "cache_read_input_tokens", 0) or 0)
    cache_write = int(getattr(usage, "cache_creation_input_tokens", 0) or 0)
    total_tokens = input_tokens + output_tokens + cache_read + cache_write
    log_usage(
        "Claude-SVG", int(os.getenv("CLAUDE_SVG_MAX_TOKENS", "7000")),
        input_tokens + cache_read + cache_write, output_tokens, total_tokens,
        getattr(response, "stop_reason", None),
    )

    safe_title = (str(title or "Claude 벡터 이미지").strip()[:200] or "Claude 벡터 이미지")
    if not safe_title.lower().endswith(".svg"):
        safe_title += ".svg"
    if context.get("group_id"):
        asset = store_group_generated_file(
            context["group_id"], safe_title, svg_bytes,
            mime_type="image/svg+xml", extension=".svg", user_id=context.get("user_id"),
        )
    else:
        asset = store_generated_file(
            context["conversation_id"], safe_title, svg_bytes,
            mime_type="image/svg+xml", extension=".svg", user_id=context.get("user_id"),
        )
    asset.update({
        "title": safe_title,
        "name": safe_title,
        "mime_type": "image/svg+xml",
        "provider": "claude-svg",
        "model": model,
        "used_tokens": total_tokens,
    })
    return asset
