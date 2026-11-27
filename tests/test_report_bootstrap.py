"""`postloop report` and `postloop bootstrap`, on a made-up Facebook export (no real posts)."""

import csv
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from postloop.adapters import load_posts
from postloop.bootstrap import _bump_year, draft_calendar, write_draft_csv
from postloop.cli import main
from postloop.htmlreport import to_html
from postloop.insights import analyze, to_markdown
from postloop.models import PublishedPost

TAIPEI = ZoneInfo("Asia/Taipei")
HEADER = ["貼文編號", "粉絲專頁編號", "標題", "發佈時間", "永久連結", "貼文類型", "日期", "觀看次數",
          "來自加強推廣的貼文的觀看次數", "觸及人數", "心情數", "留言", "分享"]
ROWS = [
    # id, title, time (US Pacific, as Meta writes it), type, views, boosted views, reach, reactions, comments, shares
    ["1", "【Meetup 2026 CfP open】\nSend your talk", "03/30/2026 19:00", "相片", 1000, 0, 600, 15, 1, 4],
    ["2", "Cover photo", "04/01/2026 10:00", "相片", 0, 0, 0, 0, 0, 0],
    ["3", "Keynote #1", "08/10/2026 01:17", "相片", 9000, 0, 5000, 140, 2, 8],
    ["4", "Everything about Meetup 2026", "09/02/2026 06:00", "相片", 10000, 8000, 6000, 30, 5, 5],
    ["5", "Two days left", "09/13/2026 05:31", "影片", 3000, 0, 2000, 25, 0, 5],
    ["6", "Two days left", "09/13/2026 05:41", "影片", 400, 0, 300, 5, 0, 0],
]


@pytest.fixture
def export(tmp_path):
    path = tmp_path / "facebook.csv"
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        for i, title, t, kind, views, boosted, reach, r, c, s in ROWS:
            w.writerow([i, "1", title, t, f"https://fb/{i}", kind, "總期間", views, boosted, reach, r, c, s])
    return path


@pytest.fixture
def posts(export):
    return load_posts(export, TAIPEI).posts


def test_boosted_views_reach_and_type_are_read(posts):
    p = next(p for p in posts if p.post_id == "4")
    assert (p.views, p.views_boosted, p.views_organic, p.reach, p.type) == (10000, 8000, 2000, 6000, "相片")
    assert p.boosted and not next(p for p in posts if p.post_id == "3").boosted


def test_report(posts):
    (fb,) = analyze(posts, top_n=2, gap_days=30)
    assert fb.platform == "facebook" and len(fb.posts) == 5  # the cover photo (no views) is left out
    assert fb.median_views_organic == 2000
    assert [p.post_id for p in fb.top] == ["3", "5"]  # ranked by organic views, so the ad comes after
    assert [p.post_id for p in fb.boosted] == ["4"]
    assert fb.gaps[0].days == (date(2026, 8, 10) - date(2026, 3, 31)).days
    assert fb.by_type["影片"] == (2, 1700)
    md = to_markdown([fb], "zh-TW")
    assert "貼文成效報告" in md and "## Facebook" in md and "Keynote #1" in md


def test_bump_year():
    assert _bump_year("PyCon TW 2026, see you in TW26", 2026, 2027) == "PyCon TW 2027, see you in TW27"
    assert _bump_year("Room 20260 and 1260 people", 2026, 2027) == "Room 20260 and 1260 people"


def test_bootstrap(posts, tmp_path):
    drafts = draft_calendar(posts, date(2026, 10, 17), date(2027, 10, 16))  # both Saturdays
    topics = [d.topic for d in drafts]
    assert topics.count("Two days left") == 1  # posted twice within minutes: kept once
    first = drafts[0]
    assert first.topic == "【Meetup 2027 CfP open】"
    assert first.planned_date.weekday() == first.last_year.published_at.weekday()
    out = tmp_path / "draft.csv"
    write_draft_csv(drafts, out)
    assert open(out, encoding="utf-8-sig").readline().startswith("Date,Weekday,Days to event,Title")


def test_bootstrap_merges_the_same_post_on_two_platforms():
    def post(platform, views):
        return PublishedPost(post_id=platform, platform=platform, message="Keynote #2",
                             published_at=datetime(2026, 8, 10, 16, tzinfo=TAIPEI), views=views)
    (draft,) = draft_calendar([post("facebook", 900), post("instagram", 1200)], date(2026, 10, 17), date(2027, 10, 16))
    assert draft.platforms == ["facebook", "instagram"] and draft.last_year.platform == "instagram"


def test_bootstrap_keeps_the_weekday_when_the_event_moves():
    p = PublishedPost(post_id="1", platform="facebook", message="Countdown",
                      published_at=datetime(2026, 9, 15, 10, tzinfo=TAIPEI), views=1)
    d = draft_calendar([p], date(2026, 10, 17), date(2027, 10, 14))[0]  # Saturday -> Thursday
    assert d.planned_date.weekday() == 1 and abs(d.days_to_event + 32) <= 3
    exact = draft_calendar([p], date(2026, 10, 17), date(2027, 10, 14), keep_weekday=False)[0]
    assert exact.days_to_event == -32


def test_cli_subcommands(export, tmp_path, capsys):
    assert main(["report", "--posts", str(export), "--timezone", "Asia/Taipei", "--out", str(tmp_path / "r")]) == 0
    assert (tmp_path / "r.md").exists() and (tmp_path / "r.csv").exists()
    assert "Post report" in capsys.readouterr().out
    out = tmp_path / "draft.csv"
    assert main(["bootstrap", "--posts", str(export), "--timezone", "Asia/Taipei",
                 "--event-date", "2026-10-17", "--next-event", "2027-10-16", "--out", str(out)]) == 0
    assert out.exists()


def test_cli_bad_input_is_one_line_not_a_traceback(export, tmp_path, capsys):
    calendar = tmp_path / "calendar.csv"
    calendar.write_text("Date,Title\n2026-09-01,Hello\n", encoding="utf-8")
    assert main(["--plan", str(calendar), "--posts", str(export), "--timezone", "Asia/Taipe"]) == 2
    assert "Unknown timezone 'Asia/Taipe'" in capsys.readouterr().err

    bad = tmp_path / "bad.toml"
    bad.write_text("foo = 1\n", encoding="utf-8")
    assert main(["--plan", str(calendar), "--posts", str(export), "--config", str(bad)]) == 2
    assert "Unknown settings" in capsys.readouterr().err


def test_html_report(posts):
    page = to_html(analyze(posts, top_n=2), "en")
    assert page.startswith("<!doctype html>") and "<title>Post report</title>" in page
    assert "Keynote #1" in page and 'href="https://fb/3"' in page
    assert "80% of 10,000 views were paid" in page          # the boosted post
    assert "<script" not in page and "http://" not in page.split("<style>")[0]  # nothing loaded from outside


def test_html_report_escapes_titles_and_skips_unsafe_links():
    post = PublishedPost(post_id="1", platform="facebook", message="<script>alert(1)</script> & more",
                         published_at=datetime(2026, 8, 10, 16, tzinfo=TAIPEI), views=10,
                         url="javascript:alert(1)")
    page = to_html(analyze([post]), "zh-TW")
    assert "<script>alert" not in page and "&lt;script&gt;" in page
    assert "javascript:" not in page and "貼文成效報告" in page


def test_cli_report_html(export, tmp_path):
    assert main(["report", "--posts", str(export), "--timezone", "Asia/Taipei", "--html",
                 "--out", str(tmp_path / "r")]) == 0
    assert (tmp_path / "r.html").read_text(encoding="utf-8").startswith("<!doctype html>")
