from datetime import date, datetime
from zoneinfo import ZoneInfo

from postloop.config import Config
from postloop.models import PlannedPost, PublishedPost
from postloop.notify import format_summary
from postloop.plan import Calendar
from postloop.reconcile import reconcile as _reconcile

TZ = ZoneInfo("Asia/Taipei")
CONFIG = Config()
COLUMNS = {"date": "Date", "title": "Title", "status": "Status", "actual_time": "實際發佈日期與時間", "url": "網址(n8n用)"}


def reconcile(planned, posts, config, today=None, columns=COLUMNS):
    return _reconcile(Calendar(planned, dict(columns)), posts, config, today=today)


def plan(row, day, topic, status=""):
    return PlannedPost(row=row, planned_date=date(2026, 9, day), topic=topic, status=status, platforms={"facebook"})


def post(pid, day, message, hour=10, minute=0):
    return PublishedPost(pid, "facebook", datetime(2026, 9, day, hour, minute, tzinfo=TZ), message, url=f"https://fb.com/{pid}")


def test_full_reconcile():
    planned = [
        plan(3, 2, "綜合highlight宣傳", status="需求填寫中"),  # posted, status stale
        plan(4, 4, "議程宣傳 Part 3", status="已發布"),       # posted, all good
        plan(5, 10, "Sprints 最後宣傳", status="需求填寫中"),  # never posted
    ]
    posts = [
        post("guide", 2, "📋【完整攻略｜綜合 highlight 一篇看懂】", hour=21),
        post("p3", 4, "〖議程亮點 #3｜資料科學〗"),
        post("dup1", 13, "🔥一般票倒數2天🔥", hour=20, minute=32),
        post("dup2", 13, "🔥一般票倒數2天🔥", hour=20, minute=41),
    ]
    config = Config(synonyms={"highlight": "完整攻略"})
    report = reconcile(planned, posts, config, today=date(2026, 9, 20))

    assert [p.row for p, _ in report.stale_status] == [3]
    assert [p.row for p in report.overdue] == [5]
    assert {p.post_id for p in report.unplanned} == {"dup1", "dup2"}
    assert len(report.duplicates) == 1

    filled = {(u.row, u.column): u.value for u in report.updates}
    assert filled[(3, "實際發佈日期與時間")] == "2026-09-02 21:00"
    assert filled[(4, "網址(n8n用)")] == "https://fb.com/p3"


def test_existing_cells_are_not_overwritten():
    row = plan(3, 4, "議程宣傳 Part 3", status="已發布")
    row.actual_time, row.url = "already there", "https://keep.me"
    report = reconcile([row], [post("p3", 4, "〖議程亮點 #3〗")], CONFIG, today=date(2026, 9, 20))
    assert report.updates == []


def test_future_posts_are_not_overdue():
    report = reconcile([plan(3, 30, "閃電秀")], [], CONFIG, today=date(2026, 9, 20))
    assert report.overdue == []


def test_summary_fits_in_one_discord_message():
    planned = [plan(3 + i, 1, f"貼文 {i}") for i in range(200)]
    other = [post("x", 1, "something unrelated", hour=1)]
    text = format_summary(reconcile(planned, other, CONFIG, today=date(2026, 9, 20)), language="zh-TW")
    assert len(text) <= 2000
    assert "日期已過" in text


def test_english_summary_when_all_good():
    text = format_summary(reconcile([], [], CONFIG), language="en")
    assert "All good" in text


def test_no_url_column_means_no_url_updates():
    columns = {k: v for k, v in COLUMNS.items() if k != "url"}
    report = reconcile([plan(4, 4, "議程宣傳 Part 3", status="已發布")], [post("p3", 4, "〖議程亮點 #3〗")],
                       CONFIG, today=date(2026, 9, 20), columns=columns)
    assert [u.column for u in report.updates] == ["實際發佈日期與時間"]
    assert report.missing_columns == ["URL"]


def test_empty_status_column_is_not_reported():
    report = reconcile([plan(3, 4, "議程宣傳 Part 3")], [post("p3", 4, "〖議程亮點 #3〗")], CONFIG, today=date(2026, 9, 20))
    assert report.stale_status == []


def test_placeholder_posts_are_ignored():
    planned = [plan(3, 18, "Day 2 活動紀錄", status="已發布")]
    posts = [post("reel", 18, "你的 Reel"), post("cover", 18, "PyCon Taiwan 更新了封面相片。")]
    report = reconcile(planned, posts, CONFIG, today=date(2026, 9, 20))
    assert report.matches["facebook"] == [] and report.unplanned == []
