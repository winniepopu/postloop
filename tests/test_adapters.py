"""Platform exports, recreated from the headers of real exports (contents made up)."""

import csv
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from postloop.adapters import load_many, load_posts

TAIPEI = ZoneInfo("Asia/Taipei")

FB_HEADER = ["貼文編號", "粉絲專頁編號", "粉絲專頁名稱", "標題", "說明", "時間長度（秒）", "發佈時間",
             "說明文字類型", "永久連結", "多文發佈貼文", "是分享的貼文", "貼文類型", "語言", "自訂標籤",
             "贊助內容狀態", "資料留言", "日期", "觀看次數", "心情、留言和分享次數", "心情數", "留言", "分享"]
IG_HEADER = ["貼文編號", "帳號編號", "帳號用戶名稱", "帳號名稱", "說明", "時間長度（秒）", "發佈時間", "永久連結",
             "貼文類型", "資料留言", "日期", "瀏覽次數", "觸及人數", "按讚數", "分享", "追蹤人數", "留言數", "儲存次數"]


def fb_row(post_id, title, text, published, date="總期間", views=100, reactions=10, comments=1, shares=2):
    values = dict.fromkeys(FB_HEADER, "")
    values.update({"貼文編號": post_id, "粉絲專頁編號": "1", "粉絲專頁名稱": "Demo", "標題": title, "說明": text,
                   "發佈時間": published, "永久連結": f"https://www.facebook.com/demo/posts/{post_id}",
                   "日期": date, "觀看次數": views, "心情數": reactions, "留言": comments, "分享": shares})
    return [values[h] for h in FB_HEADER]


def write_csv(path, rows, encoding="utf-8-sig", sep_hint=False):
    with open(path, "w", newline="", encoding=encoding) as f:
        if sep_hint:
            f.write("sep=,\n")
        csv.writer(f).writerows(rows)
    return path


def test_facebook_export_is_detected_and_converted_from_pacific_time(tmp_path):
    path = write_csv(tmp_path / "fb.csv", [FB_HEADER, fb_row("1", "", "Hello 世界", "10/19/2026 10:10")])
    loaded = load_posts(path, TAIPEI)
    assert loaded.format.platform == "facebook"
    (post,) = loaded.posts
    # Meta writes Pacific time: 10:10 PDT on 10/19 is 01:10 on 10/20 in Taipei.
    assert post.published_at == datetime(2026, 10, 20, 1, 10, tzinfo=TAIPEI)
    assert (post.reactions, post.comments, post.shares, post.views) == (10, 1, 2, 100)
    assert post.url.endswith("/1")


def test_facebook_text_can_be_in_either_column(tmp_path):
    rows = [FB_HEADER, fb_row("1", "Long title text", "", "10/19/2026 10:10"),
            fb_row("2", "short", "the description is longer", "10/19/2026 11:10")]
    posts = {p.post_id: p.message for p in load_posts(write_csv(tmp_path / "fb.csv", rows), TAIPEI).posts}
    assert posts == {"1": "Long title text", "2": "the description is longer"}


def test_daily_rows_are_added_up(tmp_path):
    rows = [FB_HEADER,
            fb_row("1", "Reel", "", "10/01/2026 10:00", date="10/01/2026", reactions=3, views=50),
            fb_row("1", "Reel", "", "10/01/2026 10:00", date="10/02/2026", reactions=2, views=20)]
    (post,) = load_posts(write_csv(tmp_path / "daily.csv", rows), TAIPEI).posts
    assert post.reactions == 5 and post.views == 70


def test_utf16_with_excel_separator_hint(tmp_path):
    path = write_csv(tmp_path / "fb16.csv", [FB_HEADER, fb_row("1", "", "嗨", "10/19/2026 10:10")],
                     encoding="utf-16", sep_hint=True)
    assert load_posts(path, TAIPEI).posts[0].message == "嗨"


def test_instagram_export(tmp_path):
    row = dict.fromkeys(IG_HEADER, "")
    row.update({"貼文編號": "9", "帳號用戶名稱": "demo", "說明": "IG post", "發佈時間": "08/03/2026 19:00",
                "永久連結": "https://www.instagram.com/p/x/", "日期": "總期間", "按讚數": 81, "留言數": 0, "分享": 6})
    loaded = load_posts(write_csv(tmp_path / "ig.csv", [IG_HEADER, [row[h] for h in IG_HEADER]]), TAIPEI)
    (post,) = loaded.posts
    assert loaded.format.platform == "instagram"
    assert post.reactions == 81 and post.published_at.hour == 10  # 19:00 PDT = 10:00 Taipei next day


def test_linkedin_export_with_note_above_header(tmp_path):
    from openpyxl import Workbook

    book = Workbook()
    book.active.title = "指標"
    sheet = book.create_sheet("全部動態")
    sheet.append(["個別動態的響應度統計。所有日期和時間皆為 UTC 時區。"])
    sheet.append(["貼文標題", "貼文連結", "貼文類型", "建立日期", "曝光次數", "點閱次數", "讚", "回應", "轉發"])
    sheet.append(["Keynote #2 announced", "https://www.linkedin.com/feed/update/1", "自然", "08/10/2026", 4125, 300, 124, 4, 8])
    book.save(path := tmp_path / "linkedin.xlsx")

    loaded = load_posts(path, TAIPEI)
    (post,) = loaded.posts
    assert loaded.format.platform == "linkedin" and loaded.sheet == "全部動態"
    assert post.has_time is False and post.timestamp() == "2026-08-10"
    assert (post.reactions, post.comments, post.shares, post.views) == (124, 4, 8, 4125)


def test_generic_csv(tmp_path):
    rows = [["platform", "created_at", "message", "reactions", "comments", "shares", "url"],
            ["Threads", "2026-08-10T08:17:47Z", "hello", "7", "0", "1", "https://threads.net/x"]]
    (post,) = load_posts(write_csv(tmp_path / "g.csv", rows), TAIPEI).posts
    assert post.platform == "threads" and post.published_at.hour == 16


def test_overlapping_exports_keep_each_post_once(tmp_path):
    a = write_csv(tmp_path / "a.csv", [FB_HEADER, fb_row("1", "", "x", "10/01/2026 10:00")])
    b = write_csv(tmp_path / "b.csv", [FB_HEADER, fb_row("1", "", "x", "10/01/2026 10:00"),
                                       fb_row("2", "", "y", "10/02/2026 10:00")])
    assert len(load_many([a, b], TAIPEI)) == 2


def test_unknown_file_gives_a_helpful_error(tmp_path):
    path = write_csv(tmp_path / "x.csv", [["日期", "Primary"], ["2026-01-01", "3"]])
    with pytest.raises(ValueError, match="not a recognized export"):
        load_posts(path, TAIPEI)
