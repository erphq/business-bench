"""Deterministically render one *public workspace* input for the no-tool study.

Call render_input on every file, sorted by workspace-relative POSIX path.
Record the filename, source bytes hash, rendered prompt hash and dependency
versions. Exclude the entire task if any file cannot be represented. This
module only reads the specified input. It never reads task definitions,
reference outputs, grading code or model responses.

Plain text preserves UTF-8, BOMs and line endings. The other formats are
conversions, not exact visual replicas. XLSX uses typed row values, original
number formats, ISO dates, merged ranges, formula text and any saved formula
results. No formulas are evaluated. General styling and page layout are not
reproduced. PDF keeps the text layer, page order and approximate horizontal
spacing. Vector graphics and exact typography are not represented. Scans are
excluded, not passed through OCR. Use this only for the known public fixtures.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, time, timedelta
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from openpyxl import load_workbook
from openpyxl.styles.numbers import is_datetime
from openpyxl.utils import get_column_letter
from pypdf import PdfReader


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _value(cell):
    v = cell.value
    if cell.data_type == "e":
        return {"excel_error": v}
    if isinstance(v, datetime) and is_datetime(cell.number_format) == "date" and v.time() == time():
        return v.date().isoformat()
    if isinstance(v, (date, datetime, time)):
        return v.isoformat()
    if isinstance(v, timedelta):
        return {"elapsed_seconds": v.total_seconds()}
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    raise ValueError(f"Unsupported Excel cell value at {cell.coordinate}")


def _ranges(cells: list[tuple[int, int]]) -> list[str]:
    """Group consecutive vertical ranges without inferring rectangular fills."""
    spans = []
    for col, row in sorted(cells):
        if spans and spans[-1][0] == col and spans[-1][2] + 1 == row:
            spans[-1][2] = row
        else:
            spans.append([col, row, row])
    return [f"{letter}{a}" + (f":{letter}{b}" if a != b else "")
            for col, a, b in spans for letter in (get_column_letter(col),)]


def _workbook(raw: bytes) -> str:
    with ZipFile(BytesIO(raw)) as package:
        if sum(m.file_size for m in package.infolist()) > 32 * 1024 * 1024:
            raise ValueError("Workbook too large for direct text rendering")
        if any(n.startswith(("xl/media/", "xl/charts/", "xl/drawings/", "xl/externalLinks/"))
               for n in package.namelist()):
            raise ValueError("Workbook contains visual objects or external links")
    workbook = load_workbook(BytesIO(raw), data_only=False, keep_links=False)
    saved = None
    lines = [
        "XLSX text export. Each row is a JSON array starting at column A. "
        "Null means blank. Merged cells store their value in the top left cell. "
        "Dates and times are ISO strings. Numbers are raw values with Excel formats listed separately. "
        "Formulas are unevaluated. A saved result may be stale or absent."
    ]
    total = 0
    for sheet in workbook.worksheets:
        if (sheet.sheet_state != "visible" or any(d.hidden for d in sheet.row_dimensions.values())
                or any(d.hidden for d in sheet.column_dimensions.values())):
            raise ValueError("Workbook has hidden sheets, rows or columns")
        total += sheet.max_row * sheet.max_column
        if total > 50000:
            raise ValueError("Workbook too large for direct text rendering")
        lines.append("Sheet " + _json(sheet.title))
        merged = sorted(map(str, sheet.merged_cells.ranges))
        if merged:
            lines.append("Merged ranges " + _json(merged))
        formats, bold, rows = {}, [], []
        for i, cells in enumerate(sheet.iter_rows(), 1):
            values = []
            for cell in cells:
                if cell.comment or cell.hyperlink:
                    raise ValueError("Cell notes or hyperlinks need manual review")
                value = _value(cell)
                if cell.data_type == "f":
                    if saved is None:
                        saved = load_workbook(BytesIO(raw), data_only=True, keep_links=False)
                    value = {"formula": value, "saved_result": _value(saved[sheet.title][cell.coordinate])}
                if value is not None:
                    if cell.number_format != "General":
                        formats.setdefault(cell.number_format, []).append((cell.column, i))
                    if cell.font.bold:
                        bold.append((cell.column, i))
                values.append(value)
            rows.append(f"{i} " + _json(values))
        if formats:
            lines.append("Number formats by range " + _json({f: _ranges(cs) for f, cs in sorted(formats.items())}))
        if bold:
            lines.append("Bold cells " + _json(_ranges(bold)))
        lines.extend(rows)
    if not workbook.worksheets:
        raise ValueError("No worksheets")
    return "\n".join(lines)


def _pdf(raw: bytes) -> str:
    doc = PdfReader(BytesIO(raw))
    if doc.is_encrypted or not doc.pages:
        raise ValueError("PDF is encrypted or has no pages")
    lines = ["PDF text export. Approximate layout, no images or OCR."]
    for i, page in enumerate(doc.pages, 1):
        plain = page.extract_text()
        if not plain.strip():
            raise ValueError(f"PDF page {i} has no usable text layer")
        if len(page.images) or page.get("/Annots"):
            raise ValueError(f"PDF page {i} includes images or annotations")
        layout = page.extract_text(extraction_mode="layout")
        if (Counter("".join(plain.split())) != Counter("".join(layout.split()))
                or "\ufffd" in layout or "\x00" in layout):
            raise ValueError(f"PDF page {i} text could not be reliably rendered")
        lines.append(f"Page {i} of {len(doc.pages)}")
        lines.append(layout)
    return "\n".join(lines)


def render_input(path: Path) -> str:
    """Return the full input text. Raise ValueError instead of truncating."""
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular workspace file")
    try:
        raw = path.read_bytes()
        ext = path.suffix.lower()
        if ext == ".xlsx":
            return _workbook(raw)
        if ext == ".pdf":
            return _pdf(raw)
        if ext not in {".txt", ".md", ".csv", ".ics"}:
            raise ValueError(f"Unsupported input extension {ext}")
        text = raw.decode("utf-8")
        if "\x00" in text:
            raise ValueError("Input contains NUL bytes")
        return text
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Cannot render {path.name} ({type(exc).__name__})") from exc
