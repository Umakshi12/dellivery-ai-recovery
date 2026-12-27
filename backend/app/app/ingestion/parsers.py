import csv
import io
from pathlib import Path
from typing import Any
from openpyxl import load_workbook

MAX_IMPORT_BYTES = 10 * 1024 * 1024
MAX_IMPORT_ROWS = 50_000

def parse_tabular_upload(filename: str, content: bytes) -> list[dict[str, Any]]:
    """Parse bounded CSV/XLSX uploads. Validation and DB writes happen in later stages."""
    if len(content) > MAX_IMPORT_BYTES:
        raise ValueError("Import exceeds the 10 MB limit")
    suffix = Path(filename).suffix.lower()
    if suffix == ".csv":
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
        rows = list(reader)
    elif suffix in {".xlsx", ".xlsm"}:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        sheet = workbook.active
        iterator = sheet.iter_rows(values_only=True)
        headers = [str(v).strip() if v is not None else "" for v in next(iterator, ())]
        rows = [dict(zip(headers, values)) for values in iterator]
        workbook.close()
    else:
        raise ValueError("Only CSV and XLSX files are supported")
    if len(rows) > MAX_IMPORT_ROWS:
        raise ValueError("Import exceeds the 50,000 row limit")
    return rows
