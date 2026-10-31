from datetime import date, datetime

import pytest

from postloop.config import Config, load_config
from postloop.models import ANY_PLATFORM
from postloop.plan import load_calendar, parse_date, rows_to_calendar


def test_parse_date_formats():
    assert parse_date(datetime(2026, 3, 31, 0, 0)) == date(2026, 3, 31)
    assert parse_date(46112) == date(2026, 3, 31)  # Google Sheets serial number
    assert parse_date("2026/03/31") == date(2026, 3, 31)
    assert parse_date("03/31", default_year=2026) == date(2026, 3, 31)
    assert parse_date("") is None and parse_date(True) is None


def test_minimal_english_calendar():
    cal = rows_to_calendar([["Date", "Title"], ["2026-11-03", "Call for speakers"]], Config())
    (row,) = cal.planned
    assert row.row == 2 and row.topic == "Call for speakers"
    assert row.platforms == {ANY_PLATFORM}  # the calendar does not say: any platform


def test_pycon_style_calendar_with_note_and_checkboxes():
    rows = [
        ["提完需求可至 team_marketing_pr 說個"],  # a note above the header
        ["委託組別", "預計\n發布日", "發文主題", "FB", "IG", "X、\nbluesky", "LinkedIn", "狀態", "實際發佈日期與時間"],
        ["議程組", datetime(2026, 3, 31), "CFP Coming soon", True, False, True, False, "已發布", None],
        [None, None, None, False, False, False, False, None, None],  # empty row
    ]
    cal = rows_to_calendar(rows, Config())
    (row,) = cal.planned
    assert cal.header_row == 2 and row.row == 3
    assert row.platforms == {"facebook", "twitter"}
    assert row.team == "議程組" and row.status == "已發布"
    assert cal.column("actual_time") == "實際發佈日期與時間"


def test_platforms_in_one_column():
    rows = [["Date", "Post", "Platforms"], ["2026-11-03", "A", "FB, IG"], ["2026-11-04", "B", "LinkedIn／X"]]
    a, b = rows_to_calendar(rows, Config()).planned
    assert a.platforms == {"facebook", "instagram"}
    assert b.platforms == {"linkedin", "twitter"}


def test_explicit_column_names():
    rows = [["When", "What"], ["2026-11-03", "A"]]
    with pytest.raises(ValueError, match="--date-col"):
        rows_to_calendar(rows, Config())
    cal = rows_to_calendar(rows, Config(columns={"date": "When", "title": "What"}))
    assert cal.planned[0].topic == "A"


def test_workbook_picks_the_sheet_with_most_posts(tmp_path):
    from openpyxl import Workbook

    book = Workbook()
    old = book.active
    old.title = "v1"
    old.append(["Date", "Title"])
    old.append(["2026-01-01", "old"])
    real = book.create_sheet("calendar")
    real.append(["Date", "Title"])
    for day in range(1, 4):
        real.append([f"2026-02-0{day}", f"post {day}"])
    book.save(path := tmp_path / "cal.xlsx")

    cal = load_calendar(path, Config())
    assert cal.sheet == "calendar" and len(cal.planned) == 3


def test_template_loads():
    from pathlib import Path

    cal = load_calendar(Path(__file__).parent.parent / "templates" / "post-calendar.csv", Config())
    assert len(cal.planned) == 4
    assert cal.planned[2].platforms == {"facebook", "instagram", "linkedin", "twitter"}
    assert cal.column("actual_time") == "Published at" and cal.column("url") == "URL"


def test_pycontw_example_config_loads():
    from pathlib import Path

    config = load_config(Path(__file__).parent.parent / "examples" / "pycontw" / "postloop.toml")
    assert config.worksheet == "貼文表單" and "shorts" in config.synonyms


def test_xlsx_calendar_can_be_saved_as_filled_csv(tmp_path):
    import csv

    from openpyxl import Workbook

    from postloop.output import write_file
    from postloop.reconcile import CellUpdate

    book = Workbook()
    book.active.title = "calendar"
    book.active.append(["Date", "Title", "Published at"])
    book.active.append(["2026-11-03", "Call for speakers", None])
    book.save(source := tmp_path / "cal.xlsx")

    cal = load_calendar(source, Config())
    write_file(source, target := tmp_path / "filled.csv", [CellUpdate(2, "Published at", "2026-11-03 10:00")], cal)
    rows = list(csv.reader(open(target, encoding="utf-8-sig")))
    assert rows[1] == ["2026-11-03", "Call for speakers", "2026-11-03 10:00"]
