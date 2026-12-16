"""Create and edit downloadable office documents for the chat tool system."""
from __future__ import annotations

import csv
import io
import json
import os
import re
from pathlib import Path
from xml.sax.saxutils import escape

MAX_DOCUMENT_CHARS = 250_000
MIME_TYPES = {
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".csv": "text/csv",
    ".json": "application/json",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".hwpx": "application/vnd.hancom.hwpx",
}
FORMAT_TO_EXTENSION = {
    "txt": ".txt", "text": ".txt", "md": ".md", "markdown": ".md",
    "csv": ".csv", "json": ".json", "pdf": ".pdf", "docx": ".docx",
    "xlsx": ".xlsx", "hwpx": ".hwpx", "hwp": ".hwpx",
}


def _safe_filename(value: str, extension: str) -> str:
    name = os.path.basename(str(value or "생성 파일")).replace("\\", "_").strip()
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)[:180].strip(" .") or "생성 파일"
    if not name.lower().endswith(extension):
        name += extension
    return name


def _parse_structured_rows(content: str):
    try:
        data = json.loads(content)
    except (TypeError, json.JSONDecodeError):
        data = None
    if isinstance(data, list):
        return {"sheets": [{"name": "Sheet1", "rows": data}]}
    if isinstance(data, dict) and isinstance(data.get("sheets"), list):
        return data
    if isinstance(data, dict) and isinstance(data.get("rows"), list):
        return {"sheets": [data]}

    # Plain CSV/TSV is also accepted as workbook input.
    sample = content[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(content), dialect))
    return {"sheets": [{"name": "Sheet1", "rows": rows}]}


def _build_xlsx(content: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter

    data = _parse_structured_rows(content)
    sheets = data.get("sheets") or [{"name": "Sheet1", "rows": []}]
    workbook = Workbook()
    first = True
    for sheet_data in sheets[:30]:
        if not isinstance(sheet_data, dict):
            continue
        name = re.sub(r'[\\/*?:\[\]]', "_", str(sheet_data.get("name") or "Sheet"))[:31] or "Sheet"
        worksheet = workbook.active if first else workbook.create_sheet()
        first = False
        worksheet.title = name
        headers = sheet_data.get("headers")
        rows = sheet_data.get("rows") or []
        if headers and not rows:
            rows = [headers]
        elif headers and rows and list(rows[0]) != list(headers):
            rows = [headers, *rows]
        for row in rows[:100_000]:
            if isinstance(row, dict):
                if worksheet.max_row == 1 and worksheet.max_column == 1 and worksheet["A1"].value is None:
                    keys = list(row.keys())
                    worksheet.append(keys)
                else:
                    keys = [cell.value for cell in worksheet[1]]
                worksheet.append([_coerce_excel_value(row.get(key)) for key in keys])
            elif isinstance(row, (list, tuple)):
                worksheet.append([_coerce_excel_value(value) for value in list(row)[:250]])
            else:
                worksheet.append([_coerce_excel_value(row)])

        if worksheet.max_row >= 1 and any(cell.value is not None for cell in worksheet[1]):
            for cell in worksheet[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="245B73")
                cell.alignment = Alignment(horizontal="center", vertical="center")
            worksheet.freeze_panes = "A2"
            worksheet.auto_filter.ref = worksheet.dimensions
        for column_cells in worksheet.columns:
            length = max((len(str(cell.value)) if cell.value is not None else 0) for cell in column_cells)
            worksheet.column_dimensions[get_column_letter(column_cells[0].column)].width = min(max(length + 2, 10), 42)
    if first:
        workbook.active.title = "Sheet1"
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def _build_docx(content: str) -> bytes:
    from docx import Document
    from docx.shared import Pt

    document = Document()
    normal = document.styles["Normal"]
    normal.font.name = "Malgun Gothic"
    normal.font.size = Pt(10)
    for raw_line in content.splitlines():
        line = raw_line.rstrip()
        if not line:
            document.add_paragraph("")
        elif line.startswith("### "):
            document.add_heading(line[4:], level=3)
        elif line.startswith("## "):
            document.add_heading(line[3:], level=2)
        elif line.startswith("# "):
            document.add_heading(line[2:], level=1)
        elif line.startswith(("- ", "* ")):
            document.add_paragraph(line[2:], style="List Bullet")
        elif re.match(r"^\d+[.)]\s+", line):
            document.add_paragraph(re.sub(r"^\d+[.)]\s+", "", line), style="List Number")
        else:
            document.add_paragraph(line)
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def _build_pdf(content: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Preformatted, PageBreak

    font_name = "Helvetica"
    try:
        # ReportLab's built-in Korean CID font avoids requiring a system font file.
        pdfmetrics.registerFont(UnicodeCIDFont("HYSMyeongJo-Medium"))
        font_name = "HYSMyeongJo-Medium"
    except Exception:
        for font_path in (
            r"C:\Windows\Fonts\malgun.ttf",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        ):
            if os.path.exists(font_path):
                from reportlab.pdfbase.ttfonts import TTFont
                try:
                    pdfmetrics.registerFont(TTFont("KoreanFont", font_path, subfontIndex=0))
                    font_name = "KoreanFont"
                    break
                except Exception:
                    continue

    output = io.BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, rightMargin=48, leftMargin=48, topMargin=48, bottomMargin=48)
    styles = getSampleStyleSheet()
    body = ParagraphStyle("KoreanBody", parent=styles["BodyText"], fontName=font_name,
                          fontSize=9.5, leading=15, textColor=colors.HexColor("#202124"),
                          alignment=TA_LEFT, spaceAfter=6, wordWrap="CJK")
    h1 = ParagraphStyle("KoreanH1", parent=styles["Heading1"], fontName=font_name,
                        fontSize=18, leading=24, textColor=colors.HexColor("#174C63"), spaceAfter=12)
    h2 = ParagraphStyle("KoreanH2", parent=styles["Heading2"], fontName=font_name,
                        fontSize=13, leading=18, textColor=colors.HexColor("#245B73"), spaceBefore=8, spaceAfter=6)
    story = []
    for line in content.splitlines():
        line = line.strip()
        if line == "---":
            story.append(Spacer(1, 10))
        elif line.startswith("# "):
            story.append(Paragraph(escape(line[2:]), h1))
        elif line.startswith("## ") or line.startswith("### "):
            story.append(Paragraph(escape(line.lstrip("# ")), h2))
        elif not line:
            story.append(Spacer(1, 5))
        else:
            safe = escape(line)
            safe = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", safe)
            story.append(Paragraph(safe, body))
    if not story:
        story.append(Paragraph("(내용 없음)", body))
    doc.build(story)
    return output.getvalue()


def _build_hwpx(content: str) -> bytes:
    from hwpx import HwpxDocument
    document = HwpxDocument.new()
    for line in content.splitlines():
        if line.startswith("### "):
            document.add_heading(line[4:], level=3)
        elif line.startswith("## "):
            document.add_heading(line[3:], level=2)
        elif line.startswith("# "):
            document.add_heading(line[2:], level=1)
        else:
            document.add_paragraph(line)
    with __import__("tempfile").NamedTemporaryFile(suffix=".hwpx", delete=False) as temp:
        path = temp.name
    try:
        document.save(path)
        return Path(path).read_bytes()
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def build_file_bytes(file_format: str, content: str) -> tuple[bytes, str, str]:
    file_format = str(file_format or "").lower().lstrip(".")
    extension = FORMAT_TO_EXTENSION.get(file_format)
    if not extension:
        raise ValueError("지원하지 않는 출력 형식입니다. txt, md, csv, json, pdf, docx, xlsx, hwpx를 사용할 수 있습니다.")
    if not isinstance(content, str) or len(content) > MAX_DOCUMENT_CHARS:
        raise ValueError("문서 내용은 250,000자 이하여야 합니다.")
    if extension == ".xlsx":
        raw = _build_xlsx(content)
    elif extension == ".docx":
        raw = _build_docx(content)
    elif extension == ".pdf":
        raw = _build_pdf(content)
    elif extension == ".hwpx":
        raw = _build_hwpx(content)
    elif extension == ".csv":
        raw = content.encode("utf-8-sig")
    elif extension == ".json":
        try:
            parsed = json.loads(content)
            raw = json.dumps(parsed, ensure_ascii=False, indent=2).encode("utf-8")
        except json.JSONDecodeError as error:
            raise ValueError("JSON 파일은 올바른 JSON 문법이어야 합니다.") from error
    else:
        raw = content.encode("utf-8")
    return raw, MIME_TYPES[extension], extension


def _coerce_excel_value(value):
    if not isinstance(value, str):
        return value
    if value.startswith("="):
        # Allow ordinary worksheet calculations, but neutralize functions that
        # can open external links, call external programs, or reach out to URLs.
        blocked = re.search(r"\b(HYPERLINK|WEBSERVICE|RTD|CALL|EXEC|REGISTER\.ID|DDE|FILTERXML)\s*\(|https?://", value, re.I)
        return "'" + value if blocked else value
    stripped = value.strip()
    if stripped.upper() in {"TRUE", "FALSE"}:
        return stripped.upper() == "TRUE"
    if re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", stripped):
        try:
            return float(stripped) if "." in stripped else int(stripped)
        except ValueError:
            return value
    return value


def edit_excel_bytes(original: bytes, updates=None, append_rows=None, create_sheets=None) -> bytes:
    from openpyxl import load_workbook
    workbook = load_workbook(io.BytesIO(original))

    for item in (updates or [])[:500]:
        sheet_name = str(item.get("sheet") or workbook.sheetnames[0])
        if sheet_name not in workbook.sheetnames:
            raise ValueError(f"엑셀 시트 '{sheet_name}'를 찾을 수 없습니다.")
        cell = str(item.get("cell") or "").upper()
        if not re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]{0,6}", cell):
            raise ValueError(f"잘못된 셀 주소입니다: {cell}")
        workbook[sheet_name][cell] = _coerce_excel_value(item.get("value"))

    for item in (append_rows or [])[:100]:
        sheet_name = str(item.get("sheet") or workbook.sheetnames[0])
        if sheet_name not in workbook.sheetnames:
            raise ValueError(f"엑셀 시트 '{sheet_name}'를 찾을 수 없습니다.")
        values = item.get("values")
        if not isinstance(values, list) or len(values) > 250:
            raise ValueError("추가할 행은 최대 250개 열의 배열이어야 합니다.")
        workbook[sheet_name].append([_coerce_excel_value(value) for value in values])

    for item in (create_sheets or [])[:20]:
        name = re.sub(r'[\\/*?:\[\]]', "_", str(item.get("name") or "추가 시트"))[:31] or "추가 시트"
        if name in workbook.sheetnames:
            raise ValueError(f"'{name}' 시트가 이미 존재합니다.")
        sheet = workbook.create_sheet(name)
        for row in (item.get("rows") or [])[:100_000]:
            if isinstance(row, list):
                sheet.append([_coerce_excel_value(value) for value in row[:250]])
            else:
                sheet.append([_coerce_excel_value(row)])
    try:
        workbook.calculation.fullCalcOnLoad = True
        workbook.calculation.forceFullCalc = True
        workbook.calculation.calcMode = "auto"
    except AttributeError:
        pass
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def create_file_asset(conversation_id: int, user_id: int, filename: str, file_format: str,
                      content: str, context: dict) -> dict:
    from services.media_storage import store_generated_file, store_group_generated_file
    raw, mime_type, extension = build_file_bytes(file_format, content)
    safe_name = _safe_filename(filename, extension)
    if context.get("group_id"):
        asset = store_group_generated_file(
            context["group_id"], safe_name, raw, mime_type, extension, user_id=user_id,
        )
    else:
        asset = store_generated_file(conversation_id, safe_name, raw, mime_type, extension, user_id=user_id)
    context.setdefault("generated_assets", []).append(asset)
    return asset


def edit_attached_file_asset(context: dict, output_filename: str, content: str = "",
                             updates=None, append_rows=None, create_sheets=None) -> dict:
    from services.media_storage import store_generated_file, store_group_generated_file
    attachment = context.get("attachment")
    if not attachment or not isinstance(attachment.get("bytes"), (bytes, bytearray)):
        raise ValueError("수정할 첨부파일의 원본 데이터가 없습니다. 파일을 다시 첨부해 주세요.")
    conversation_id = context.get("conversation_id")
    user_id = context.get("user_id")
    group_id = context.get("group_id")
    if not user_id or (not conversation_id and not group_id):
        raise ValueError("파일을 저장할 대화 정보가 없습니다.")

    original_name = str(attachment.get("name") or "첨부파일")
    original_ext = Path(original_name).suffix.lower()
    if original_ext == ".xlsx":
        if not any((updates, append_rows, create_sheets)) and not content.strip():
            raise ValueError("엑셀을 수정할 작업이 없습니다. 셀 변경, 행 추가, 새 시트 또는 전체 내용 중 하나를 제공해 주세요.")
        raw = edit_excel_bytes(bytes(attachment["bytes"]), updates, append_rows, create_sheets)
        extension = ".xlsx"
    else:
        if not content.strip():
            raise ValueError("수정된 문서의 전체 내용을 제공해야 새 파일로 저장할 수 있습니다.")
        # HWP 5.0 documents are edited and delivered as HWPX, the supported write format.
        output_format = "hwpx" if original_ext in {".hwp", ".hwpx"} else original_ext.lstrip(".")
        raw, mime_type, extension = build_file_bytes(output_format, content)
    mime_type = MIME_TYPES.get(extension, "application/octet-stream")
    safe_name = _safe_filename(output_filename or f"수정_{Path(original_name).stem}", extension)
    if group_id:
        asset = store_group_generated_file(
            group_id, safe_name, raw, mime_type, extension, user_id=user_id,
        )
    else:
        asset = store_generated_file(conversation_id, safe_name, raw, mime_type, extension, user_id=user_id)
    context.setdefault("generated_assets", []).append(asset)
    return asset
