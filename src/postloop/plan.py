"""Read a post calendar: any table with a date and a title.

Only two columns are required. Everything else is optional and found by name:

    date      預計發布日 / 發布日 / 日期 / Date / Planned date ...
    title     發文主題 / 主題 / 標題 / Title / Topic / Post ...
    platforms either checkbox columns (FB, IG, LinkedIn ...) or one column
              with names separated by commas ("FB, IG")
    status, team, published at, URL

Column names can also be given explicitly in the config or on the command line.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from .config import Config
from .models import ANY_PLATFORM, PlannedPost
from .tabular import column_index, find_header, normalize, read_sheets

ALIASES: dict[str, tuple[str, ...]] = {
    "date": ("預計發布日", "預計發佈日", "發布日期", "發佈日期", "發布日", "日期",
             "date", "planned date", "publish date", "post date", "scheduled date"),
    "title": ("發文主題", "貼文主題", "主題", "標題", "title", "topic", "post", "subject", "headline"),
    "status": ("狀態", "status"),
    "team": ("委託組別", "組別", "team", "requested by", "owner"),
    "actual_time": ("實際發佈日期與時間", "實際發布日期與時間", "實際發布時間", "實際發佈時間",
                    "published at", "published_at", "actual time", "posted at"),
    "url": ("網址(n8n用)", "網址", "貼文網址", "url", "link", "post url", "permalink"),
    "platforms": ("平台", "管道", "platforms", "platform", "channels", "channel"),
}

# Checkbox column names, and words in a "platforms" cell, mapped to platform names.
PLATFORM_WORDS: dict[str, str] = {
    "fb": "facebook", "facebook": "facebook", "臉書": "facebook",
    "ig": "instagram", "instagram": "instagram",
    "linkedin": "linkedin", "li": "linkedin",
    "x": "twitter", "twitter": "twitter", "x、bluesky": "twitter",
    "threads": "threads", "thread": "threads",
    "bluesky": "bluesky", "mastodon": "mastodon", "discord": "discord",
}

_SERIAL_EPOCH = date(1899, 12, 30)  # Google Sheets and Excel count days from here


@dataclass
class Calendar:
    planned: list[PlannedPost]
    columns: dict[str, str] = field(default_factory=dict)  # field -> header text in the sheet
    header_row: int = 1  # 1-based
    sheet: str | None = None  # which sheet of a workbook it came from

    def column(self, name: str) -> str | None:
        return self.columns.get(name)


def parse_date(value: Any, default_year: int | None = None) -> date | None:
    """Accept datetimes, sheet serial numbers and common text formats."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return _SERIAL_EPOCH + timedelta(days=int(value))
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    year = default_year or date.today().year
    for fmt in ("%m/%d", "%m-%d", "%m/%d/%Y"):  # "03/31" as a sheet displays it
        try:
            parsed = datetime.strptime(text, fmt)
            return parsed.date() if "%Y" in fmt else parsed.replace(year=year).date()
        except ValueError:
            pass
    return None


def _ticked(value: Any) -> bool:
    return value is True or str(value).strip().upper() in {"TRUE", "1", "V", "Y", "YES", "✓", "✔"}


def _platform_columns(header: Sequence[Any], config: Config) -> dict[int, str]:
    """Checkbox columns: from the config if given, otherwise recognized by name."""
    if config.platforms:
        found = {column_index(header, [name]): platform for name, platform in config.platforms.items()}
        return {i: p for i, p in found.items() if i is not None}
    return {
        i: PLATFORM_WORDS[normalize(cell)]
        for i, cell in enumerate(header)
        if normalize(cell) in PLATFORM_WORDS
    }


def _platforms_from_text(text: str) -> set[str]:
    words = re.split(r"[,，、/／;；+\s]+", text.lower())
    return {PLATFORM_WORDS[w] for w in words if w in PLATFORM_WORDS}


def rows_to_calendar(rows: Sequence[Sequence[Any]], config: Config) -> Calendar:
    aliases = {name: list(values) for name, values in ALIASES.items()}
    for name, header_text in config.columns.items():  # explicit names win
        if header_text:
            aliases[name] = [header_text]

    if config.header_row:
        header_index = config.header_row - 1
    else:
        header_index = find_header(rows, [aliases["date"], aliases["title"]])
        if header_index is None:
            raise ValueError(
                "Could not find the calendar's header row: no row has both a date column "
                f"({', '.join(aliases['date'][:4])}...) and a title column ({', '.join(aliases['title'][:4])}...). "
                "Name them with --date-col and --title-col."
            )
    header = list(rows[header_index])
    idx = {name: column_index(header, names) for name, names in aliases.items()}
    if idx["date"] is None or idx["title"] is None:
        raise ValueError(f"Calendar needs a date and a title column. Header found: {header}")

    checkbox_cols = {} if idx["platforms"] is not None else _platform_columns(header, config)
    columns = {name: str(header[i]) for name, i in idx.items() if i is not None}

    def cell(row: Sequence[Any], name: str) -> Any:
        i = idx[name]
        return row[i] if i is not None and i < len(row) and row[i] is not None else ""

    planned = []
    for number, row in enumerate(rows[header_index + 1:], start=header_index + 2):
        topic = str(cell(row, "title")).strip()
        planned_date = parse_date(cell(row, "date"))
        if not topic or planned_date is None:
            continue
        if idx["platforms"] is not None:
            platforms = _platforms_from_text(str(cell(row, "platforms"))) or {ANY_PLATFORM}
        elif checkbox_cols:
            platforms = {p for i, p in checkbox_cols.items() if i < len(row) and _ticked(row[i])}
        else:
            platforms = {ANY_PLATFORM}
        planned.append(PlannedPost(
            row=number,
            planned_date=planned_date,
            topic=topic,
            team=str(cell(row, "team")).strip(),
            status=str(cell(row, "status")).strip(),
            platforms=platforms,
            actual_time=str(cell(row, "actual_time")).strip(),
            url=str(cell(row, "url")).strip(),
        ))
    return Calendar(planned, columns, header_index + 1)


def load_calendar(path: str | Path, config: Config) -> Calendar:
    """From a .csv, .xlsx or .xls file: the configured sheet, else the one with the most posts."""
    sheets = read_sheets(path)
    if config.worksheet:
        if config.worksheet not in sheets:
            raise ValueError(f"No sheet named {config.worksheet!r}. Sheets: {list(sheets)}")
        calendar = rows_to_calendar(sheets[config.worksheet], config)
        calendar.sheet = config.worksheet
        return calendar
    # Workbooks often keep old copies ("v1", "v3") next to the real calendar:
    # use the sheet with the most planned posts.
    found, errors = [], []
    for name, rows in sheets.items():
        try:
            cal = rows_to_calendar(rows, config)
            found.append((len(cal.planned), name, cal))
        except ValueError as e:
            errors.append(f"{name}: {e}")
    if not found:
        raise ValueError("No sheet looks like a post calendar.\n" + "\n".join(errors))
    _, name, calendar = max(found, key=lambda f: f[0])
    calendar.sheet = name
    return calendar


def open_worksheet(sheet_id: str, config: Config, credentials_json: str | None = None):
    """Open a live Google Sheet. Credentials: a service account's JSON key (string)."""
    import json
    import os

    try:
        import gspread
    except ImportError as e:  # pragma: no cover
        raise ImportError("Google Sheets support needs gspread: pip install 'postloop[sheets]'") from e
    credentials_json = credentials_json or os.environ.get("GOOGLE_CREDENTIALS")
    if not credentials_json:
        raise ValueError("--sheet-id needs GOOGLE_CREDENTIALS: a service account's JSON key")
    client = gspread.service_account_from_dict(json.loads(credentials_json))
    book = client.open_by_key(sheet_id)
    return book.worksheet(config.worksheet) if config.worksheet else book.sheet1


def load_calendar_gsheet(worksheet, config: Config) -> Calendar:
    # Unformatted values give real booleans and date serials instead of "TRUE" and "03/31".
    return rows_to_calendar(worksheet.get_all_values(value_render_option="UNFORMATTED_VALUE"), config)
