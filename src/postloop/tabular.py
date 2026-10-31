"""Read tables from the files organizers actually have: CSV, .xlsx and .xls.

Platform exports are messier than they look. Meta's CSVs can be UTF-16 with an
Excel `sep=,` hint on the first line; LinkedIn's export is a legacy .xls with a
note above the header. This module hides all of that and returns plain rows.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

Rows = list[list[Any]]


def normalize(name: object) -> str:
    """Compare headers without case, spaces or line breaks ("預計\\n發布日" == "預計發布日")."""
    return "".join(str(name or "").split()).lower()


def decode(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    for encoding in ("utf-8-sig", "cp950", "latin-1"):  # cp950: Big5 files saved by Excel in Taiwan
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("Could not decode file")  # latin-1 never fails; kept for type checkers


def read_csv(path: str | Path) -> Rows:
    text = decode(Path(path).read_bytes())
    lines = text.splitlines(keepends=True)
    delimiter = ","
    if lines and lines[0].strip().lower().startswith("sep="):  # Excel hint, e.g. "sep=,"
        delimiter = lines[0].strip()[4:] or ","
        text = "".join(lines[1:])
    return [row for row in csv.reader(io.StringIO(text), delimiter=delimiter)]


def read_xlsx(path: str | Path) -> dict[str, Rows]:
    try:
        from openpyxl import load_workbook
    except ImportError as e:  # pragma: no cover
        raise ImportError("Reading .xlsx needs openpyxl: pip install 'postloop[xlsx]'") from e
    book = load_workbook(path, read_only=True, data_only=True)
    return {sheet.title: [list(r) for r in sheet.iter_rows(values_only=True)] for sheet in book.worksheets}


def read_xls(path: str | Path) -> dict[str, Rows]:
    try:
        import xlrd
    except ImportError as e:
        raise ImportError(
            f"{Path(path).name} is a legacy .xls file. Install support with "
            "pip install 'postloop[xls]', or open it and save it as .xlsx."
        ) from e
    book = xlrd.open_workbook(path)
    return {
        sheet.name: [sheet.row_values(i) for i in range(sheet.nrows)]
        for sheet in book.sheets()
    }


def read_sheets(path: str | Path) -> dict[str, Rows]:
    """Every sheet in a file, as {sheet name: rows}. A CSV is one sheet named after the file."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in (".xlsx", ".xlsm"):
        return read_xlsx(path)
    if suffix == ".xls":
        return read_xls(path)
    return {path.stem: read_csv(path)}


def find_header(rows: Sequence[Sequence[Any]], required: Iterable[Iterable[str]], scan: int = 10) -> int | None:
    """Index of the first row that contains one alias of every required column.

    Exports often put a title or a note above the real header, so the header
    is found by content instead of assuming it is row 1.
    """
    groups = [{normalize(a) for a in aliases} for aliases in required]
    for i, row in enumerate(rows[:scan]):
        cells = {normalize(c) for c in row}
        if all(group & cells for group in groups):
            return i
    return None


def column_index(header: Sequence[Any], aliases: Iterable[str]) -> int | None:
    """Position of the first alias found in the header."""
    cells = [normalize(c) for c in header]
    for alias in aliases:
        key = normalize(alias)
        if key in cells:
            return cells.index(key)
    return None
