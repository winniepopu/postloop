from datetime import date, datetime
from zoneinfo import ZoneInfo

from postloop.matching import clean_topic, match_posts, ordinals, text_similarity
from postloop.models import PlannedPost, PublishedPost

TZ = ZoneInfo("Asia/Taipei")


def plan(row, day, topic, platforms=("facebook",)):
    return PlannedPost(row=row, planned_date=date(2026, 8, day), topic=topic, platforms=set(platforms))


def post(pid, day, message, hour=10, platform="facebook"):
    return PublishedPost(pid, platform, datetime(2026, 8, day, hour, tzinfo=TZ), message)


def test_clean_topic_drops_notes_and_reads_parts():
    assert clean_topic("CFP 提醒投稿 3(圖: 行銷組, 文: 議程組)") == "CFP 提醒投稿 3"
    assert "#2" in clean_topic("議程宣傳 Part 2")


def test_ordinals_understand_chinese_and_english():
    assert ordinals("議程亮點 #3") == {3}
    assert ordinals("Day 2 活動紀錄") == {2}
    assert ordinals("PyCon TW 2026的第二天") == {2}
    assert ordinals("CFP 延期至 6/1") == set()


def test_text_similarity_works_without_spaces():
    assert text_similarity("贊助招募", "📣【PyCon Taiwan 2026 贊助招募開始！】") == 1.0
    assert text_similarity("贊助招募", "早鳥票開賣") == 0.0


def test_late_post_is_still_matched():
    matches = match_posts([plan(3, 9, "Keynote #2 介紹 高天")], [post("a", 10, "🧠【Keynote #2 | 高天 Tian Gao】")], "facebook")
    assert len(matches) == 1
    assert matches[0].days_late == 1


def test_series_posts_go_to_the_right_number():
    planned = [plan(3, 28, "議程宣傳 Part 1"), plan(4, 31, "議程宣傳 Part 2")]
    posts = [post("one", 28, "【議程亮點 #1｜核心】"), post("two", 31, "【議程亮點 #2｜AI】")]
    got = {m.planned.row: m.post.post_id for m in match_posts(planned, posts, "facebook")}
    assert got == {3: "one", 4: "two"}


def test_each_post_is_used_once():
    planned = [plan(3, 10, "早鳥票倒數"), plan(4, 10, "早鳥票倒數")]
    matches = match_posts(planned, [post("only", 10, "早鳥票倒數三天！")], "facebook")
    assert len(matches) == 1


def test_posts_outside_the_window_are_ignored():
    assert match_posts([plan(3, 1, "贊助招募")], [post("a", 20, "贊助招募開始")], "facebook") == []


def test_date_only_guess_is_flagged():
    matches = match_posts([plan(3, 8, "Panel 議程宣傳")], [post("a", 8, "🤖 不只共存，還要生存", hour=23)], "facebook")
    assert matches and matches[0].guess


def test_rows_without_the_platform_are_skipped():
    planned = [plan(3, 10, "早鳥票倒數", platforms=("instagram",))]
    assert match_posts(planned, [post("a", 10, "早鳥票倒數")], "facebook") == []
