"""Write results: back into the calendar, or out to a CSV for sharing."""

from __future__ import annotations

import csv
import shutil
from pathlib import Path

from .plan import Calendar
from .reconcile import CellUpdate, Report
from .tabular import column_index, read_csv, read_sheets


def _column_numbers(header: list, names: set[str]) -> dict[str, int]:
    """1-based column number for each header text."""
    found = {}
    for name in names:
        i = column_index(header, [name])
        if i is None:
            raise ValueError(f"Column {name!r} not found in calendar header")
        found[name] = i + 1
    return found


def write_gsheet(worksheet, updates: list[CellUpdate], calendar: Calendar) -> int:
    """Fill the cells in a live Google Sheet. Returns the number written."""
    from gspread.utils import rowcol_to_a1

    if not updates:
        return 0
    cols = _column_numbers(worksheet.row_values(calendar.header_row), {u.column for u in updates})
    worksheet.batch_update(
        [{"range": rowcol_to_a1(u.row, cols[u.column]), "values": [[u.value]]} for u in updates],
        value_input_option="USER_ENTERED",
    )
    return len(updates)


def write_file(source: str | Path, target: str | Path, updates: list[CellUpdate], calendar: Calendar,
               worksheet: str | None = None) -> int:
    """Save a filled copy of a .csv or .xlsx calendar. The original is never touched."""
    source, target = Path(source), Path(target)
    if target.suffix.lower() == ".csv":  # also works for an .xlsx calendar: saves that sheet as CSV
        if source.suffix.lower() == ".csv":
            rows = read_csv(source)
        else:
            sheets = read_sheets(source)
            name = worksheet or calendar.sheet or next(iter(sheets))
            rows = [["" if c is None else c for c in r] for r in sheets[name]]
        cols = _column_numbers(rows[calendar.header_row - 1], {u.column for u in updates}) if updates else {}
        for u in updates:
            row = rows[u.row - 1]
            row.extend([""] * (cols[u.column] - len(row)))
            row[cols[u.column] - 1] = u.value
        with open(target, "w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerows(rows)
        return len(updates)

    if source.suffix.lower() not in (".xlsx", ".xlsm"):
        raise ValueError("Save the filled copy as .csv, or as .xlsx when the calendar is .xlsx.")
    from openpyxl import load_workbook

    shutil.copyfile(source, target)
    book = load_workbook(target, keep_vba=target.suffix.lower() == ".xlsm")  # else saving drops the macros
    sheet = book[worksheet] if worksheet else _find_sheet(book, calendar)
    header = [c.value for c in sheet[calendar.header_row]]
    cols = _column_numbers(header, {u.column for u in updates}) if updates else {}
    for u in updates:
        sheet.cell(row=u.row, column=cols[u.column], value=u.value)
    book.save(target)
    return len(updates)


def _find_sheet(book, calendar: Calendar):
    """The sheet whose header row holds the calendar's columns."""
    wanted = set(calendar.columns.values())
    for sheet in book.worksheets:
        header = {str(c.value) for c in sheet[calendar.header_row] if c.value is not None}
        if wanted <= header:
            return sheet
    return book.worksheets[0]


def write_report_csv(report: Report, path: str | Path) -> None:
    """One line per calendar row, with what each platform shows. Opens in Excel and Sheets."""
    platforms = sorted(report.matches)
    by_row = {(m.planned.row, p): m for p, ms in report.matches.items() for m in ms}
    stale = {p.row for p, _ in report.stale_status}
    overdue = {p.row for p in report.overdue}
    review = {(m.planned.row, m.post.platform) for m in report.needs_review}

    fields = ["row", "planned_date", "team", "topic", "status"]
    for p in platforms:
        fields += [f"{p}_published", f"{p}_days_late", f"{p}_reactions", f"{p}_comments",
                   f"{p}_shares", f"{p}_views", f"{p}_url", f"{p}_match"]
    fields += ["flags"]

    with open(path, "w", newline="", encoding="utf-8-sig") as f:  # BOM: Excel reads Chinese correctly
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in report.planned:
            line = {"row": row.row, "planned_date": row.planned_date.isoformat(),
                    "team": row.team, "topic": row.topic, "status": row.status}
            for p in platforms:
                m = by_row.get((row.row, p))
                if m:
                    line.update({
                        f"{p}_published": m.post.timestamp(), f"{p}_days_late": m.days_late,
                        f"{p}_reactions": m.post.reactions, f"{p}_comments": m.post.comments,
                        f"{p}_shares": m.post.shares, f"{p}_views": m.post.views, f"{p}_url": m.post.url,
                        f"{p}_match": "guess" if m.guess else ("check" if (row.row, p) in review else "ok"),
                    })
            flags = []
            if row.row in stale:
                flags.append("status not updated")
            if row.row in overdue:
                flags.append("overdue")
            line["flags"] = "; ".join(flags)
            writer.writerow(line)
