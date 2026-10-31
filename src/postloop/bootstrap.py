"""`postloop bootstrap`: turn last year's posts into a draft calendar for the next event.

A community that runs a yearly event posts much the same things each year: the
call for proposals, the speakers, the tickets, the countdown. This takes every
post from around last year's event, works out how many days before (or after)
the event it went out, and places it the same number of days before the next
event, on the same weekday. The result is a starting point to edit, not a plan.

Only the event date is used as an anchor. If a deadline moves (early bird ends a
week later this year), move those rows by hand.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from .models import PublishedPost


@dataclass
class DraftPost:
    planned_date: date
    days_to_event: int          # negative = before the event
    topic: str
    last_year: PublishedPost    # the best-performing copy, when it went out on several platforms
    platforms: list[str] = field(default_factory=list)
    top_performer: bool = False


def _normalize(text: str) -> str:
    """Text for comparing headlines: letters and digits only, lower case."""
    return re.sub(r"[\W_]+", "", text).lower()


def _same_weekday(target: date, weekday: int, max_shift: int = 3) -> date:
    """The day nearest ``target`` (within max_shift days) that falls on ``weekday``."""
    for shift in sorted(range(-max_shift, max_shift + 1), key=abs):
        d = target + timedelta(days=shift)
        if d.weekday() == weekday:
            return d
    return target


def _bump_year(text: str, old: int, new: int) -> str:
    """Change last year's year to next year's: "PyCon TW 2026" and "TW26" alike."""
    text = re.sub(rf"(?<!\d){old}(?!\d)", str(new), text)
    return re.sub(rf"(?<=[A-Za-z]){old % 100:02d}(?!\d)", f"{new % 100:02d}", text)


def _group_copies(posts: list[PublishedPost], days: int = 2) -> list[tuple[PublishedPost, list[str]]]:
    """One entry per post, even if it went out on several platforms or twice within a few days.

    The copy with the most organic views stands for the group.
    """
    groups: list[tuple[PublishedPost, list[str]]] = []
    for p in sorted(posts, key=lambda p: p.views_organic, reverse=True):
        key = _normalize(p.headline)
        for best, platforms in groups:
            if _normalize(best.headline) == key and abs((best.published_at - p.published_at).days) <= days:
                if p.platform not in platforms:
                    platforms.append(p.platform)
                break
        else:
            groups.append((p, [p.platform]))
    return sorted(groups, key=lambda g: g[0].published_at)


def draft_calendar(posts: list[PublishedPost], last_event: date, next_event: date,
                   days_before: int = 240, days_after: int = 14, keep_weekday: bool = True) -> list[DraftPost]:
    window = [p for p in posts
              if p.has_text and -days_before <= (p.published_at.date() - last_event).days <= days_after]
    groups = _group_copies(window)
    if not groups:
        return []

    # The top quarter by organic views is worth a look first.
    ranked = sorted(best.views_organic for best, _ in groups)
    cutoff = ranked[int(len(ranked) * 0.75)] if len(ranked) >= 4 else ranked[-1]

    drafts = []
    for best, platforms in groups:
        offset = (best.published_at.date() - last_event).days
        planned = next_event + timedelta(days=offset)
        if keep_weekday:
            planned = _same_weekday(planned, best.published_at.weekday())
        drafts.append(DraftPost(
            planned_date=planned,
            days_to_event=(planned - next_event).days,
            topic=_bump_year(best.headline, last_event.year, next_event.year),
            last_year=best,
            platforms=sorted(platforms),
            top_performer=best.views_organic >= cutoff and best.views_organic > 0,
        ))
    return sorted(drafts, key=lambda d: d.planned_date)


def write_draft_csv(drafts: list[DraftPost], path: str | Path) -> None:
    """A calendar to paste into a sheet. UTF-8 with BOM so Excel shows Chinese correctly."""
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Date", "Weekday", "Days to event", "Title", "Platforms", "Repeat?",
                    "Last year", "Last year organic views", "Last year boosted", "Last year link"])
        for d in drafts:
            p = d.last_year
            w.writerow([d.planned_date.isoformat(), d.planned_date.strftime("%a"), d.days_to_event, d.topic,
                        ", ".join(d.platforms), "★ top performer" if d.top_performer else "",
                        p.published_at.strftime("%Y-%m-%d"), p.views_organic, "yes" if p.boosted else "", p.url])


def summary(drafts: list[DraftPost], next_event: date, language: str = "en") -> str:
    if not drafts:
        return "去年活動前後沒有找到貼文。" if language == "zh-TW" else "No posts found around last year's event."
    months: dict[str, int] = {}
    for d in drafts:
        key = d.planned_date.strftime("%Y-%m")
        months[key] = months.get(key, 0) + 1
    first = drafts[0]
    stars = [d for d in drafts if d.top_performer]
    bars = [f"  {m}  {'█' * n} {n}" for m, n in months.items()]
    starred = [f"  {d.planned_date}  {d.topic}" for d in stars]
    if language == "zh-TW":
        return "\n".join([f"{next_event} 活動的日曆草稿：{len(drafts)} 篇貼文",
                          f"第一篇在活動前 {-first.days_to_event} 天（{first.planned_date}）：{first.topic}", "",
                          "每月篇數：", *bars, "",
                          f"去年自然觀看最高的 {len(stars)} 篇（規劃時可優先參考）：", *starred, "",
                          "截止日（早鳥、投稿）如果跟去年不同，請手動調整那幾篇。"])
    return "\n".join([f"Draft calendar for {next_event}: {len(drafts)} posts",
                      f"First post {-first.days_to_event} days before the event ({first.planned_date}): {first.topic}",
                      "", "Posts per month:", *bars, "",
                      f"The {len(stars)} posts with the most organic views last year (worth a look first):", *starred,
                      "", "If a deadline (early bird, proposals) moved this year, move those rows by hand."])
