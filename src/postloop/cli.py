"""Command line.

    postloop --plan calendar.csv --posts facebook.csv instagram.csv linkedin.xlsx   check the calendar
    postloop report --posts facebook.csv                                           what worked
    postloop bootstrap --posts facebook.csv --event-date ... --next-event ...      draft next year's calendar

Nothing is written anywhere unless you ask: --write saves a filled copy of the
calendar (or fills the live Google Sheet), --discord sends the summary.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from pathlib import Path

from . import __version__
from .commands import bootstrap, report
from .adapters import LoadedFile, load_many
from .config import load_config
from .notify import format_summary, send_discord
from .output import write_file, write_gsheet, write_report_csv
from .plan import load_calendar, load_calendar_gsheet, open_worksheet
from .reconcile import reconcile


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="postloop",
        description="Check a post calendar against what was actually posted. "
                    "No calendar yet? Try `postloop report` or `postloop bootstrap`.",
        epilog="Other commands:\n"
               "  postloop report --posts ...      what worked, from platform exports alone\n"
               "  postloop bootstrap --posts ...   draft next year's calendar from last year's posts\n"
               "Run `postloop report -h` or `postloop bootstrap -h` for their options.\n\n"
               "Exports: Meta Business Suite > Insights > Content > Export data (Facebook and Instagram "
               "separately); LinkedIn page > Analytics > Content > Export.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--version", action="version", version=f"postloop {__version__}")

    cal = p.add_mutually_exclusive_group(required=True)
    cal.add_argument("--plan", metavar="FILE", help="post calendar: .csv, .xlsx or .xls")
    cal.add_argument("--sheet-id", help="Google Sheet ID of a live calendar (needs GOOGLE_CREDENTIALS)")
    p.add_argument("--posts", metavar="FILE", nargs="+", required=True,
                   help="platform exports (Facebook, Instagram, LinkedIn) or a generic CSV; as many as you like")

    p.add_argument("--config", help="TOML settings file (optional)")
    p.add_argument("--worksheet", help="sheet/tab name in the calendar (default: found automatically)")
    p.add_argument("--date-col", help="calendar column with the planned date")
    p.add_argument("--title-col", help="calendar column with the post title")
    p.add_argument("--timezone", help='your timezone, e.g. "Asia/Taipei" (default: this computer\'s)')
    p.add_argument("--lang", choices=["en", "zh-TW"], help="summary language")
    p.add_argument("--today", type=date.fromisoformat, help="pretend today is YYYY-MM-DD")

    p.add_argument("--report", metavar="CSV", help="save the row-by-row result as CSV")
    p.add_argument("--write", action="store_true", help="fill the empty published-at/URL cells")
    p.add_argument("--out", help="with --plan --write: where to save the filled copy (.xlsx or .csv)")
    p.add_argument("--discord", action="store_true", help="send the summary to $DISCORD_WEBHOOK")
    p.add_argument("-q", "--quiet", action="store_true", help="only print the summary")
    return p


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv and argv[0] in SUBCOMMANDS:
        return SUBCOMMANDS[argv[0]](argv[1:])
    return check(argv)


def check(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    say = (lambda *a: None) if args.quiet else (lambda *a: print(*a, file=sys.stderr))

    try:
        config = load_config(args.config)
        for name, value in (("date", args.date_col), ("title", args.title_col)):
            if value:
                config.columns[name] = value
        if args.worksheet:
            config.worksheet = args.worksheet
        if args.timezone:
            config.timezone = args.timezone
        if args.lang:
            config.language = args.lang

        worksheet = None
        if args.sheet_id:
            worksheet = open_worksheet(args.sheet_id, config)
            calendar = load_calendar_gsheet(worksheet, config)
        else:
            calendar = load_calendar(args.plan, config)
        where = f" in sheet {calendar.sheet!r}" if calendar.sheet and args.plan and not args.plan.endswith(".csv") else ""
        say(f"Calendar: {len(calendar.planned)} planned posts{where} "
            f"(date: {calendar.column('date')!r}, title: {calendar.column('title')!r})")

        def describe(loaded: LoadedFile) -> None:
            say(f"Posts:    {loaded.path.name} → {loaded.format.name}, {len(loaded.posts)} posts")

        posts = load_many(args.posts, config.tz, config.export_timezone, on_file=describe)
    except (ValueError, ImportError, FileNotFoundError) as e:
        print(f"postloop: {e}", file=sys.stderr)
        return 2

    report = reconcile(calendar, posts, config, today=args.today)
    summary = format_summary(report, config.language)
    say("")
    print(summary)

    if args.report:
        write_report_csv(report, args.report)
        say(f"\nReport saved to {args.report}")

    if args.write:
        if worksheet is not None:
            n = write_gsheet(worksheet, report.updates, calendar)
            say(f"\nFilled {n} cells in the Google Sheet")
        else:
            source = Path(args.plan)
            target = Path(args.out) if args.out else source.with_name(f"{source.stem}_filled{source.suffix}")
            if target.resolve() == source.resolve():
                print("postloop: --out must not be the calendar itself", file=sys.stderr)
                return 2
            n = write_file(source, target, report.updates, calendar, config.worksheet)
            say(f"\nFilled {n} cells, saved to {target}")

    if args.discord:
        webhook = os.environ.get("DISCORD_WEBHOOK")
        if not webhook:
            print("postloop: DISCORD_WEBHOOK is not set; summary not sent", file=sys.stderr)
            return 1
        send_discord(webhook, summary)
        say("\nSummary sent to Discord")
    return 0


SUBCOMMANDS = {"check": check, "report": report, "bootstrap": bootstrap}


if __name__ == "__main__":
    raise SystemExit(main())
