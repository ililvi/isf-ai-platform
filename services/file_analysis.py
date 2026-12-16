"""Decode a browser attachment once and prepare compact text for model adapters."""
import base64
import binascii
import csv
import io
import json
import os
import re
import zipfile
import xml.etree.ElementTree as ET

from openai import OpenAI
from pypdf import PdfReader

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
MAX_EXTRACTED_CHARS = 35_000
MAX_ARCHIVE_BYTES = 50 * 1024 * 1024
OFFICE_MIME_TYPES = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".hwp": "application/x-hwp",
    ".hwpx": "application/vnd.hancom.hwpx",
}
EXTENSION_MIME_TYPES = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".gif": "image/gif", ".webp": "image/webp", ".pdf": "application/pdf",
    ".txt": "text/plain", ".md": "text/markdown", ".csv": "text/csv",
    ".json": "application/json", ".xml": "application/xml",
    ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".mp4": "audio/mp4",
    ".wav": "audio/wav", ".ogg": "audio/ogg", ".webm": "audio/webm",
    ".flac": "audio/flac", ".aac": "audio/aac",
    **OFFICE_MIME_TYPES,
}
TEXT_MIME_TYPES = {
    "text/plain", "text/markdown", "text/csv", "application/json",
    "application/xml", "text/xml",
}
IMAGE_MIME_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp"}
AUDIO_MIME_TYPES = {
    "audio/mpeg", "audio/mp3", "audio/mp4", "audio/wav", "audio/x-wav",
    "audio/ogg", "audio/webm", "audio/flac", "audio/aac",
}


def _office_xml_text(raw, suffix):
    main_ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    word_ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    drawing_ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if sum(item.file_size for item in archive.infolist()) > MAX_ARCHIVE_BYTES:
            raise ValueError("압축 해제 후 파일 크기가 허용 한도(50MB)를 초과합니다.")

        if suffix == ".docx":
            xml = archive.read("word/document.xml")
            root = ET.fromstring(xml)
            paragraphs = []
            for paragraph in root.iter(f"{{{word_ns}}}p"):
                value = "".join(node.text or "" for node in paragraph.iter(f"{{{word_ns}}}t"))
                if value:
                    paragraphs.append(value)
            return "\n".join(paragraphs)[:MAX_EXTRACTED_CHARS]

        if suffix == ".pptx":
            slide_names = [
                name for name in archive.namelist()
                if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
            ]
            slide_names.sort(key=lambda name: int(re.search(r"slide(\d+)", name).group(1)))
            slides = []
            text_size = 0
            for name in slide_names:
                root = ET.fromstring(archive.read(name))
                lines = [node.text or "" for node in root.iter(f"{{{drawing_ns}}}t")]
                slide_text = " ".join(value for value in lines if value)
                slides.append(slide_text)
                text_size += len(slide_text)
                if text_size >= MAX_EXTRACTED_CHARS:
                    break
            return "\n".join(slides)[:MAX_EXTRACTED_CHARS]

        if suffix == ".xlsx":
            from openpyxl import load_workbook
            # Bound decompressed archive size and worksheet dimensions before iterating.
            with zipfile.ZipFile(io.BytesIO(raw)) as workbook_archive:
                if sum(item.file_size for item in workbook_archive.infolist()) > MAX_ARCHIVE_BYTES:
                    raise ValueError("압축 해제 후 파일 크기가 허용 한도(50MB)를 초과합니다.")
            workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=False)
            rows = []
            text_size = 0
            try:
                for sheet in workbook.worksheets:
                    max_row = min(sheet.max_row or 0, 20_000)
                    max_column = min(sheet.max_column or 0, 100)
                    rows.append(f"[시트: {sheet.title} | 행 {sheet.max_row}, 열 {sheet.max_column}]")
                    if max_row and max_column:
                        for row in sheet.iter_rows(max_row=max_row, max_col=max_column):
                            populated = []
                            for cell in row:
                                if cell.value is None:
                                    continue
                                value = str(cell.value)
                                if len(value) > 1500:
                                    value = value[:1500] + "…"
                                populated.append(f"{cell.coordinate}={value}")
                            if populated:
                                row_text = " | ".join(populated)
                                rows.append(row_text)
                                text_size += len(row_text)
                                if text_size >= MAX_EXTRACTED_CHARS:
                                    return "\n".join(rows)[:MAX_EXTRACTED_CHARS]
                if any((sheet.max_row or 0) > 20_000 or (sheet.max_column or 0) > 100 for sheet in workbook.worksheets):
                    rows.append("[참고: 파일이 크거나 범위가 넓어 시트당 최대 20,000행·100열까지만 읽었습니다.]")
                return "\n".join(rows)[:MAX_EXTRACTED_CHARS]
            finally:
                workbook.close()

    raise ValueError("지원하지 않는 Office 문서 형식입니다.")


def prepare_attachment(file_info):
    if not file_info:
        return None
    if not isinstance(file_info, dict):
        raise ValueError("첨부파일 형식이 올바르지 않습니다.")
    data_url = file_info.get("data", "")
    name = str(file_info.get("name") or "첨부파일")[:255]
    extension = os.path.splitext(name)[1].lower()
    mime_type = str(file_info.get("mime_type") or "application/octet-stream").split(";", 1)[0].lower()
    # Browser/drag-and-drop clients sometimes omit File.type. Trust a known
    # filename extension in that case so image previews and model routing do
    # not depend on client MIME metadata being present.
    if extension in OFFICE_MIME_TYPES:
        mime_type = OFFICE_MIME_TYPES[extension]
    elif extension in EXTENSION_MIME_TYPES and mime_type in {"", "application/octet-stream"}:
        mime_type = EXTENSION_MIME_TYPES[extension]
    if not isinstance(data_url, str) or not data_url:
        return {"name": str(file_info.get("name") or "첨부파일"), "mime_type": mime_type, "bytes": b"", "text": ""}
    encoded = data_url.split(",", 1)[-1]
    if len(encoded) > (MAX_ATTACHMENT_BYTES * 4 // 3) + 8:
        raise ValueError("첨부파일은 10MB 이하만 업로드할 수 있습니다.")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ValueError("첨부파일 데이터가 올바르지 않습니다.") from error
    if len(raw) > MAX_ATTACHMENT_BYTES:
        raise ValueError("첨부파일은 10MB 이하만 업로드할 수 있습니다.")

    text = ""
    if mime_type.startswith("image/") and mime_type not in IMAGE_MIME_TYPES:
        raise ValueError("이미지는 JPEG, PNG, GIF, WEBP 형식만 지원합니다.")
    if mime_type.startswith("audio/") and mime_type not in AUDIO_MIME_TYPES:
        raise ValueError("음성은 MP3, MP4/M4A, WAV, OGG, WEBM, FLAC, AAC 형식만 지원합니다.")
    if mime_type == "application/pdf" or name.lower().endswith(".pdf"):
        try:
            reader = PdfReader(io.BytesIO(raw))
        except Exception as error:
            raise ValueError("PDF 파일을 읽지 못했습니다. 파일이 손상됐거나 암호화됐는지 확인해 주세요.") from error
        text = "\n".join((page.extract_text() or "") for page in reader.pages[:50])[:MAX_EXTRACTED_CHARS]
        mime_type = "application/pdf"
    elif mime_type in TEXT_MIME_TYPES or re.search(r"\.(txt|md|csv|json|xml)$", name, re.I):
        try:
            decoded_text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            decoded_text = raw.decode("cp949", errors="replace") if name.lower().endswith(".csv") else raw.decode("utf-8", errors="replace")
        text = decoded_text[:MAX_EXTRACTED_CHARS]
        if mime_type == "text/csv" or name.lower().endswith(".csv"):
            try:
                reader = csv.DictReader(io.StringIO(decoded_text))
                row_count = 0
                numeric = {}
                for row in reader:
                    row_count += 1
                    if row_count > 100_000:
                        break
                    for column, value in row.items():
                        try:
                            number = float(value) if value not in (None, "") else None
                        except (TypeError, ValueError):
                            continue
                        if number is not None:
                            stats = numeric.setdefault(column, {"count": 0, "sum": 0.0, "min": number, "max": number})
                            stats["count"] += 1
                            stats["sum"] += number
                            stats["min"] = min(stats["min"], number)
                            stats["max"] = max(stats["max"], number)
                summaries = [
                    f"{column}: count={stats['count']}, min={stats['min']:g}, max={stats['max']:g}, mean={stats['sum'] / stats['count']:g}"
                    for column, stats in numeric.items() if stats["count"]
                ]
                text += "\n\n[CSV 기본 분석: 최대 100,000행을 훑은 결과]\n"
                text += f"행 수(상한 포함): {row_count}\n열: {', '.join(reader.fieldnames or [])}\n"
                text += "\n".join(summaries[:30])
            except (csv.Error, UnicodeError):
                pass
        if mime_type == "application/json":
            try:
                text = json.dumps(json.loads(text), ensure_ascii=False, indent=2)[:MAX_EXTRACTED_CHARS]
            except json.JSONDecodeError:
                pass
    elif extension in {".docx", ".xlsx", ".pptx"}:
        try:
            text = _office_xml_text(raw, extension)
        except (zipfile.BadZipFile, KeyError, ET.ParseError, RuntimeError, OSError, ValueError) as error:
            raise ValueError("Office 문서가 손상됐거나 올바른 형식이 아닙니다.") from error
        except Exception as error:
            raise ValueError("Office 문서의 구조를 읽지 못했습니다. 파일 형식과 손상 여부를 확인해 주세요.") from error
    elif extension in {".hwp", ".hwpx"}:
        import tempfile
        try:
            from hwpx import HwpxDocument
        except ImportError as error:
            raise RuntimeError("한글 파일을 읽으려면 python-hwpx 패키지가 필요합니다. requirements.txt 설치 후 다시 실행해 주세요.") from error
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=extension, delete=False) as temp_file:
                temp_file.write(raw)
                temp_path = temp_file.name
            document = HwpxDocument.open(temp_path)
            text = document.text.plain()[:MAX_EXTRACTED_CHARS]
        except Exception as error:
            raise ValueError("한글 문서를 읽지 못했습니다. 암호화·손상 여부와 HWP 버전을 확인해 주세요.") from error
        finally:
            if temp_path:
                try:
                    os.remove(temp_path)
                except OSError:
                    pass
    elif mime_type.startswith("audio/"):
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("음성 전사(STT)를 사용하려면 OPENAI_API_KEY를 설정해야 합니다.")
        extension = name.rsplit(".", 1)[-1] if "." in name else "webm"
        transcript = OpenAI(api_key=api_key).audio.transcriptions.create(
            model=os.getenv("STT_MODEL", "gpt-transcribe"),
            file=(name if "." in name else f"recording.{extension}", raw, mime_type),
        )
        text = f"[음성 전사]\n{transcript.text}"[:MAX_EXTRACTED_CHARS]
    elif mime_type.startswith("image/"):
        pass
    else:
        raise ValueError("지원 형식은 이미지, PDF, TXT, CSV, JSON, XML, Markdown, DOCX, XLSX, PPTX, HWP, HWPX, 음성입니다.")
    text = text[:MAX_EXTRACTED_CHARS]
    return {"name": name, "mime_type": mime_type, "bytes": raw, "base64": encoded,
            "data_url": data_url, "text": text}
