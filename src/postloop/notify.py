"""Turn a Report into a short message, and send it to Discord."""

from __future__ import annotations

import json
import urllib.request

from .reconcile import Report

LABELS = {
    "zh-TW": {
        "title": "📅 貼文日曆對帳結果",
        "matched": "對到 {n} 篇已發布的貼文",
        "updates": "✍️ 可自動補上的欄位：{n} 格",
        "stale": "🟡 已經發了，但狀態還沒改",
        "overdue": "🔴 日期已過，還沒找到貼文",
        "review": "🔍 配對信心較低，請人工確認",
        "unplanned": "❓ 不在日曆上的貼文",
        "duplicates": "♊ 疑似重複發文",
        "all_good": "✅ 一切正常，沒有需要處理的項目",
        "more": "…還有 {n} 筆",
        "empty": "空白",
        "missing": "ℹ️ 日曆沒有「{cols}」欄位，所以沒有自動填寫",
    },
    "en": {
        "title": "📅 Post calendar check",
        "matched": "Matched {n} published posts",
        "updates": "✍️ Cells that can be filled in: {n}",
        "stale": "🟡 Posted, but status not updated",
        "overdue": "🔴 Date passed, no post found",
        "review": "🔍 Low-confidence matches, please check",
        "unplanned": "❓ Posts missing from the calendar",
        "duplicates": "♊ Possibly posted twice",
        "all_good": "✅ All good, nothing to do",
        "more": "…and {n} more",
        "empty": "empty",
        "missing": "ℹ️ The calendar has no {cols} column, so nothing was filled in",
    },
}

DISCORD_LIMIT = 2000


def _section(title: str, lines: list[str], more: str, limit: int = 8) -> list[str]:
    if not lines:
        return []
    shown = [f"• {line}" for line in lines[:limit]]
    if len(lines) > limit:
        shown.append(more.format(n=len(lines) - limit))
    return ["", f"**{title}**", *shown]


def format_summary(report: Report, language: str = "en") -> str:
    t = LABELS.get(language, LABELS["en"])
    rows = {m.planned.row for ms in report.matches.values() for m in ms}
    out = [f"**{t['title']}**", t["matched"].format(n=len(rows))]
    if report.updates:
        out.append(t["updates"].format(n=len(report.updates)))
    if report.missing_columns and rows:
        out.append(t["missing"].format(cols=" / ".join(report.missing_columns)))

    d = lambda day: day.strftime("%m/%d")  # noqa: E731
    out += _section(
        t["stale"],
        [f"{d(p.planned_date)} {p.topic} ({p.status or t['empty']} → {m.post.platform} {m.post.timestamp()[5:]})" for p, m in report.stale_status],
        t["more"],
    )
    out += _section(t["overdue"], [f"{d(p.planned_date)} {p.topic}" for p in report.overdue], t["more"])
    out += _section(
        t["review"],
        [f"{d(m.planned.planned_date)} {m.planned.topic} ↔ [{m.post.platform}] {m.post.headline[:30]}" for m in report.needs_review],
        t["more"],
    )
    out += _section(
        t["unplanned"],
        [f"{p.published_at:%m/%d} [{p.platform}] {p.headline[:40]}" for p in report.unplanned],
        t["more"],
    )
    out += _section(
        t["duplicates"],
        [f"{a.published_at:%m/%d %H:%M} [{a.platform}] {a.headline[:40]}" for a, _ in report.duplicates],
        t["more"],
    )
    issues = (report.stale_status, report.overdue, report.needs_review, report.unplanned, report.duplicates)
    if not any(issues):
        out += ["", t["all_good"]]

    text = "\n".join(out)
    return text if len(text) <= DISCORD_LIMIT else text[: DISCORD_LIMIT - 1] + "…"


def send_discord(webhook_url: str, content: str) -> None:
    """Post a message through a Discord webhook (standard library only)."""
    request = urllib.request.Request(
        webhook_url,
        data=json.dumps({"content": content}).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "postloop"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        response.read()
