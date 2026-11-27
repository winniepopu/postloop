"""`postloop report` and `postloop bootstrap`: work from platform exports alone, no calendar needed.

    postloop report    --posts facebook.csv instagram.csv [--html]
    postloop bootstrap --posts facebook.csv --event-date 2026-10-17 --next-event 2027-10-16
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .adapters import load_many
from .bootstrap import draft_calendar, summary, write_draft_csv
from .config import Config, load_config
from .htmlreport import to_html
from .insights import analyze, to_markdown, write_posts_table


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--posts", metavar="FILE", nargs="+", required=True,
                   help="platform exports (Facebook, Instagram, LinkedIn) or a generic CSV")
    p.add_argument("--config", help="TOML settings file (optional)")
    p.add_argument("--timezone", help='your timezone, e.g. "Asia/Seoul" (default: this computer\'s)')
    p.add_argument("--lang", choices=["en", "zh-TW"], help="summary language")


def _setup(args) -> tuple[Config, list]:
    config = load_config(args.config)
    if args.timezone:
        config.timezone = args.timezone
    if args.lang:
        config.language = args.lang
    posts = load_many(args.posts, config.tz, config.export_timezone)
    return config, posts


def report(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="postloop report",
                                description="What worked, from platform exports alone. No calendar needed.")
    _common(p)
    p.add_argument("--top", type=int, default=5, help="how many top posts to list per platform")
    p.add_argument("--gap-days", type=int, default=14, help="report stretches with no posts longer than this")
    p.add_argument("--out", default="post_report", help="output path without extension (.md and .csv are written)")
    p.add_argument("--html", action="store_true", help="also save the report as one HTML page to share")
    args = p.parse_args(argv)
    try:
        config, posts = _setup(args)
        results = analyze(posts, top_n=args.top, gap_days=args.gap_days)
    except (ValueError, ImportError, FileNotFoundError) as e:
        print(f"postloop: {e}", file=sys.stderr)
        return 2
    text = to_markdown(results, config.language, args.gap_days)
    print(text)
    out = Path(args.out)
    out.with_suffix(".md").write_text(text, encoding="utf-8")
    write_posts_table(results, out.with_suffix(".csv"))
    saved = [out.with_suffix(".md"), out.with_suffix(".csv")]
    if args.html:
        out.with_suffix(".html").write_text(to_html(results, config.language, args.gap_days), encoding="utf-8")
        saved.append(out.with_suffix(".html"))
    print("Saved " + ", ".join(str(s) for s in saved), file=sys.stderr)
    return 0


def bootstrap(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="postloop bootstrap",
                                description="Turn last year's posts into a draft calendar for the next event.")
    _common(p)
    p.add_argument("--event-date", required=True, type=date.fromisoformat, help="last event's first day, YYYY-MM-DD")
    p.add_argument("--next-event", required=True, type=date.fromisoformat, help="next event's first day, YYYY-MM-DD")
    p.add_argument("--days-before", type=int, default=240, help="include posts up to this many days before the event")
    p.add_argument("--days-after", type=int, default=14, help="and up to this many days after it")
    p.add_argument("--exact-days", action="store_true",
                   help="keep the exact number of days to the event instead of moving to the same weekday")
    p.add_argument("--out", default="draft_calendar.csv", help="where to save the draft calendar")
    args = p.parse_args(argv)
    try:
        config, posts = _setup(args)
    except (ValueError, ImportError, FileNotFoundError) as e:
        print(f"postloop: {e}", file=sys.stderr)
        return 2
    drafts = draft_calendar(posts, args.event_date, args.next_event, args.days_before, args.days_after,
                            keep_weekday=not args.exact_days)
    print(summary(drafts, args.next_event, config.language))
    if drafts:
        write_draft_csv(drafts, args.out)
        print(f"\nSaved {args.out}", file=sys.stderr)
    return 0
