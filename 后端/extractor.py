import pdfplumber
from docx import Document
import os
import csv as csv_mod
import io


class ExtractionError(Exception):
    pass


def extract_text(file_path: str) -> str:
    ext = os.path.splitext(file_path)[1].lower()

    if ext == ".pdf":
        return _extract_pdf(file_path)
    elif ext == ".docx":
        return _extract_docx(file_path)
    elif ext == ".txt":
        return _extract_txt(file_path)
    else:
        raise ExtractionError(f"不支持的文件格式: {ext}")


def _extract_pdf(path: str) -> str:
    try:
        parts = []
        with pdfplumber.open(path) as pdf:
            for pi, page in enumerate(pdf.pages):
                text = page.extract_text()
                if text:
                    parts.append(text)

                tables = page.extract_tables()
                for ti, table in enumerate(tables):
                    if table:
                        rows = [" | ".join([c or "" for c in row]) for row in table]
                        parts.append(f"\n[表-P{pi+1}T{ti+1}]\n" + "\n".join(rows))

        if not parts:
            raise ExtractionError("PDF 未提取到文本，可能是扫描件")
        return "\n\n".join(parts)
    except ExtractionError:
        raise
    except Exception as e:
        raise ExtractionError(f"PDF 解析失败: {str(e)}")


def _extract_docx(path: str) -> str:
    try:
        doc = Document(path)
        parts = []

        # Extract paragraphs
        for p in doc.paragraphs:
            if p.text.strip():
                parts.append(p.text)

        # Extract tables
        for ti, table in enumerate(doc.tables):
            rows_data = []
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                rows_data.append(" | ".join(cells))
            parts.append(f"\n[表{ti+1}]\n" + "\n".join(rows_data))

        result = "\n".join(parts)
        if not result.strip():
            raise ExtractionError("DOCX 文件没有可提取的文本")
        return result
    except ExtractionError:
        raise
    except Exception as e:
        raise ExtractionError(f"DOCX 解析失败: {str(e)}")


def _extract_txt(path: str) -> str:
    for encoding in ("utf-8", "gbk", "gb2312", "latin-1"):
        try:
            with open(path, "r", encoding=encoding) as f:
                content = f.read().strip()
            if content:
                return content
        except (UnicodeDecodeError, UnicodeError):
            continue
    raise ExtractionError("TXT 文件编码无法识别，请使用 UTF-8 编码")


# ═══════════════════════════════════════════
# Data file extraction (CSV, XLSX, XLS)
# ═══════════════════════════════════════════

def extract_data_file(path: str) -> str:
    """Extract data from CSV/XLSX/XLS into a plain-text table summary."""
    ext = os.path.splitext(path)[1].lower()

    if ext == ".csv":
        return _extract_csv(path)
    elif ext in (".xlsx", ".xls"):
        return _extract_xlsx(path)
    else:
        raise ExtractionError(f"不支持的数据格式: {ext}")


def _extract_csv(path: str) -> str:
    for encoding in ("utf-8", "utf-8-sig", "gbk", "gb2312", "latin-1"):
        try:
            with open(path, "r", encoding=encoding, newline="") as f:
                reader = csv_mod.reader(f)
                rows = [row for row in reader]
            if not rows:
                return ""
            return _format_table(rows)
        except (UnicodeDecodeError, UnicodeError):
            continue
    raise ExtractionError("CSV 编码无法识别")


def _extract_xlsx(path: str) -> str:
    try:
        from openpyxl import load_workbook
    except ImportError:
        raise ExtractionError("请安装 openpyxl: pip install openpyxl")

    wb = load_workbook(path, read_only=True, data_only=True)
    sheet = wb.active
    rows = [[str(c.value) if c.value is not None else "" for c in row] for row in sheet.iter_rows()]
    wb.close()
    return _format_table(rows) if rows else ""


def _format_table(rows: list) -> str:
    """Format 2D list as readable table text, capped at 200 rows."""
    if len(rows) > 200:
        summary_rows = rows[:10] + rows[-10:]
        header = f"[数据共 {len(rows)} 行，{len(rows[0])} 列，显示前10行和后10行]\n"
    else:
        summary_rows = rows
        header = f"[数据共 {len(rows)} 行，{len(rows[0]) if rows else 0} 列]\n"

    lines = [header]
    for row in summary_rows:
        lines.append(" | ".join(row))
    return "\n".join(lines)
