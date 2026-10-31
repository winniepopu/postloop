"""`postloop report`: what worked, from the platform exports alone. No calendar needed.

For a community that has never kept a post calendar, this is the first step:
look at what was actually posted and what people responded to.

Numbers are described, not tested: a community posts tens of times a year, too
few to say that one weekday or hour is better. Medians are used because one viral
or boosted post can be larger than all the others together.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from statistics import median

from .models import PublishedPost

PLATFORM_NAMES = {"facebook": "Facebook", "instagram": "Instagram", "linkedin": "LinkedIn"}


def engagement(p: PublishedPost) -> int:
    return p.reactions + p.comments + p.shares


@dataclass
class Gap:
    start: date  # day of the last post before the gap
    end: date    # day of the first post after it

    @property
    def days(self) -> int:
        return (self.end - self.start).days


@dataclass
class PlatformInsights:
    platform: str
    posts: list[PublishedPost]
    median_views_organic: float
    median_engagement: float
    top: list[PublishedPost]               # by organic views
    boosted: list[PublishedPost]
    by_type: dict[str, tuple[int, float]]  # type -> (posts, median organic views)
    per_month: dict[str, int]              # "2026-08" -> posts
    gaps: list[Gap]                        # long stretches with no posts


def analyze_platform(platform: str, posts: list[PublishedPost], top_n: int = 5,
                     gap_days: int = 14) -> PlatformInsights:
    posts = sorted(posts, key=lambda p: p.published_at)
    types: dict[str, list[int]] = defaultdict(list)
    months: dict[str, int] = defaultdict(int)
    for p in posts:
        types[p.type or "?"].append(p.views_organic)
        months[p.published_at.strftime("%Y-%m")] += 1
    days = sorted({p.published_at.date() for p in posts})
    gaps = [Gap(a, b) for a, b in zip(days, days[1:]) if (b - a).days > gap_days]
    return PlatformInsights(
        platform=platform,
        posts=posts,
        median_views_organic=median(p.views_organic for p in posts),
        median_engagement=median(engagement(p) for p in posts),
        top=sorted(posts, key=lambda p: p.views_organic, reverse=True)[:top_n],
        boosted=[p for p in posts if p.boosted],
        by_type={t: (len(v), median(v)) for t, v in sorted(types.items(), key=lambda kv: -len(kv[1]))},
        per_month=dict(sorted(months.items())),
        gaps=sorted(gaps, key=lambda g: g.days, reverse=True),
    )


def analyze(posts: list[PublishedPost], top_n: int = 5, gap_days: int = 14) -> list[PlatformInsights]:
    """One summary per platform. Posts with no views (a cover photo change) are left out."""
    by_platform: dict[str, list[PublishedPost]] = defaultdict(list)
    for p in posts:
        if p.views > 0:
            by_platform[p.platform].append(p)
    if not by_platform:
        raise ValueError("no posts with views to analyze")
    return [analyze_platform(name, items, top_n, gap_days)
            for name, items in sorted(by_platform.items(), key=lambda kv: -len(kv[1]))]


TEXT = {
    "en": {
        "title": "Post report",
        "period": "{n} posts from {first} to {last}",
        "median": "Typical post (median): {views:,} organic views, {eng:,} reactions, comments and shares",
        "top": "Top posts by organic views",
        "times": "{x:.1f}× typical",
        "boosted": "Boosted posts (views from the ad)",
        "boosted_line": "{share:.0%} of {views:,} views were paid",
        "types": "By post type",
        "types_line": "{n} posts, median {views:,} organic views",
        "months": "Posts per month",
        "gaps": "Longest stretches with no posts",
        "gap_line": "{days} days, {start} → {end}",
        "no_gaps": "No gaps longer than {d} days.",
        "note": "With this few posts, read these as descriptions, not proof.",
    },
    "zh-TW": {
        "title": "貼文成效報告",
        "period": "共 {n} 篇貼文，{first} 至 {last}",
        "median": "一般貼文（中位數）：自然觀看 {views:,} 次，心情、留言和分享 {eng:,} 次",
        "top": "自然觀看最多的貼文",
        "times": "一般貼文的 {x:.1f} 倍",
        "boosted": "加強推廣的貼文（廣告帶來的觀看）",
        "boosted_line": "{views:,} 次觀看中有 {share:.0%} 來自廣告",
        "types": "依貼文類型",
        "types_line": "{n} 篇，自然觀看中位數 {views:,}",
        "months": "每月貼文數",
        "gaps": "最長的空窗期",
        "gap_line": "{days} 天，{start} → {end}",
        "no_gaps": "沒有超過 {d} 天的空窗期。",
        "note": "貼文數量不多，以上是描述，不是統計上的結論。",
    },
}


def to_markdown(results: list[PlatformInsights], language: str = "en", gap_days: int = 14) -> str:
    t = TEXT.get(language, TEXT["en"])
    out = [f"# {t['title']}", ""]
    for r in results:
        base = r.median_views_organic or 1
        first, last = r.posts[0].published_at.date(), r.posts[-1].published_at.date()
        out += [f"## {PLATFORM_NAMES.get(r.platform, r.platform)}", "",
                t["period"].format(n=len(r.posts), first=first, last=last), "",
                t["median"].format(views=round(r.median_views_organic), eng=round(r.median_engagement)), "",
                f"### {t['top']}", ""]
        for p in r.top:
            link = f"[{p.headline}]({p.url})" if p.url else p.headline
            out.append(f"- {p.published_at:%Y-%m-%d} · {p.views_organic:,} · "
                       f"{t['times'].format(x=p.views_organic / base)} · {link}")
        if r.boosted:
            out += ["", f"### {t['boosted']}", ""]
            for p in r.boosted:
                share = p.views_boosted / p.views if p.views else 0
                out.append(f"- {p.published_at:%Y-%m-%d} · "
                           f"{t['boosted_line'].format(share=share, views=p.views)} · {p.headline}")
        if any(k != "?" for k in r.by_type):
            out += ["", f"### {t['types']}", ""]
            out += [f"- {k}: {t['types_line'].format(n=n, views=round(v))}" for k, (n, v) in r.by_type.items()]
        out += ["", f"### {t['months']}", ""]
        out += [f"- {m}: {'█' * n} {n}" for m, n in r.per_month.items()]
        out += ["", f"### {t['gaps']}", ""]
        out += ([f"- {t['gap_line'].format(days=g.days, start=g.start, end=g.end)}" for g in r.gaps[:5]]
                or [t["no_gaps"].format(d=gap_days)])
        out.append("")
    out += [f"_{t['note']}_", ""]
    return "\n".join(out)


def write_posts_table(results: list[PlatformInsights], path: str | Path) -> None:
    """Every post with its numbers, for a spreadsheet. UTF-8 with BOM so Excel shows Chinese correctly."""
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["published", "weekday", "platform", "type", "headline", "views", "views_organic",
                    "views_boosted", "vs_typical", "reach", "engagement", "comments", "shares", "url"])
        for r in results:
            base = r.median_views_organic or 1
            for p in r.posts:
                w.writerow([p.timestamp(), p.published_at.strftime("%a"), p.platform, p.type, p.headline,
                            p.views, p.views_organic, p.views_boosted, round(p.views_organic / base, 1),
                            p.reach, engagement(p), p.comments, p.shares, p.url])
