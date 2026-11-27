"""`postloop report --html`: the same report as one HTML page to share with the team.

The page is a single file with no scripts and nothing loaded from the internet,
so it opens offline, can be attached to an email or dropped in a shared drive,
and shows the same numbers as the Markdown report. Post titles come from the
platform exports, so every piece of text is escaped before it goes in.
"""

from __future__ import annotations

from datetime import datetime
from html import escape

from . import __version__
from .insights import PLATFORM_NAMES, PlatformInsights, TEXT, engagement

HTML_TEXT = {
    "en": {
        "posts": "Posts",
        "median_views": "Typical organic views",
        "median_eng": "Typical reactions, comments & shares",
        "boosted_n": "Boosted posts",
        "organic": "Organic",
        "paid": "From the ad",
        "all_posts": "All {n} posts",
        "col_date": "Date",
        "col_title": "Post",
        "col_type": "Type",
        "col_views": "Organic views",
        "col_vs": "vs typical",
        "col_eng": "Engagement",
        "made": "Made with postloop {v} on {d}",
        "lang": "en",
    },
    "zh-TW": {
        "posts": "貼文數",
        "median_views": "一般貼文的自然觀看",
        "median_eng": "一般貼文的心情、留言和分享",
        "boosted_n": "加強推廣的貼文",
        "organic": "自然觀看",
        "paid": "廣告帶來",
        "all_posts": "全部 {n} 篇貼文",
        "col_date": "日期",
        "col_title": "貼文",
        "col_type": "類型",
        "col_views": "自然觀看",
        "col_vs": "與一般貼文相比",
        "col_eng": "互動",
        "made": "由 postloop {v} 產生於 {d}",
        "lang": "zh-Hant-TW",
    },
}

CSS = """
:root {
  color-scheme: light;
  --surface: #fcfcfb; --surface-2: #f3f2ee; --line: #e3e1da;
  --text: #0b0b0b; --text-2: #52514e; --text-3: #7a7873;
  --organic: #2a78d6; --paid: #eb6834; --link: #1f5fae;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    color-scheme: dark;
    --surface: #1a1a19; --surface-2: #242422; --line: #34332f;
    --text: #f0efec; --text-2: #c3c2b7; --text-3: #8f8d86;
    --organic: #3987e5; --paid: #d95926; --link: #7fb0f0;
  }
}
:root[data-theme="dark"] {
  color-scheme: dark;
  --surface: #1a1a19; --surface-2: #242422; --line: #34332f;
  --text: #f0efec; --text-2: #c3c2b7; --text-3: #8f8d86;
  --organic: #3987e5; --paid: #d95926; --link: #7fb0f0;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--surface); color: var(--text);
  font: 16px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans TC", "PingFang TC", sans-serif; }
main { max-width: 960px; margin: 0 auto; padding: 32px 16px 64px; }
h1 { font-size: 28px; margin: 0 0 4px; }
h2 { font-size: 22px; margin: 48px 0 4px; padding-top: 24px; border-top: 1px solid var(--line); }
h3 { font-size: 16px; margin: 32px 0 12px; color: var(--text-2); }
a { color: var(--link); }
.sub { color: var(--text-2); margin: 0; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin-top: 16px; }
.tile { background: var(--surface-2); border-radius: 10px; padding: 14px 16px; }
.tile .v { font-size: 28px; font-weight: 700; font-variant-numeric: tabular-nums; }
.tile .k { color: var(--text-2); font-size: 14px; }
.bars { display: grid; gap: 10px; }
.bar-row { display: grid; grid-template-columns: minmax(0, 1fr); gap: 4px; }
.bar-label { display: flex; justify-content: space-between; gap: 12px; font-size: 14px; }
.bar-label .t { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.bar-label .n { color: var(--text-2); font-variant-numeric: tabular-nums; white-space: nowrap; }
.track { display: flex; gap: 2px; height: 12px; }
.seg { height: 100%; border-radius: 0 4px 4px 0; min-width: 2px; }
.seg.organic { background: var(--organic); }
.seg.paid { background: var(--paid); }
.track .seg:not(:last-child) { border-radius: 0; }
.legend { display: flex; gap: 16px; font-size: 14px; color: var(--text-2); margin-bottom: 10px; }
.legend i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 6px; vertical-align: -1px; }
.months { display: flex; align-items: flex-end; gap: 6px; height: 140px; padding-top: 18px; border-bottom: 1px solid var(--line); }
.month { flex: 1; display: flex; flex-direction: column; justify-content: flex-end; align-items: center; height: 100%; min-width: 0; }
.month .col { width: 100%; max-width: 36px; background: var(--organic); border-radius: 4px 4px 0 0; }
.month .c { font-size: 12px; color: var(--text-2); font-variant-numeric: tabular-nums; }
.month-axis { display: flex; gap: 6px; }
.month-axis span { flex: 1; text-align: center; font-size: 11px; color: var(--text-3); min-width: 0; overflow: hidden; }
ul.plain { list-style: none; padding: 0; margin: 0; }
ul.plain li { padding: 6px 0; border-bottom: 1px solid var(--line); }
details { margin-top: 24px; }
summary { cursor: pointer; color: var(--text-2); }
.table-wrap { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; font-size: 14px; margin-top: 12px; }
th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--line); vertical-align: top; }
th { color: var(--text-2); font-weight: 600; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.note { color: var(--text-3); font-size: 14px; margin-top: 48px; }
"""


def _link(text: str, url: str) -> str:
    """A link only for real web addresses: export files are not trusted input."""
    safe = escape(text)
    if url.startswith(("https://", "http://")):
        return f'<a href="{escape(url, quote=True)}">{safe}</a>'
    return safe


def _pct(part: float, whole: float) -> str:
    return f"{100 * part / whole:.2f}%" if whole else "0%"


def _platform(r: PlatformInsights, t: dict, h: dict, gap_days: int) -> str:
    base = r.median_views_organic or 1
    first, last = r.posts[0].published_at.date(), r.posts[-1].published_at.date()
    out = [
        f"<h2>{escape(PLATFORM_NAMES.get(r.platform, r.platform))}</h2>",
        f'<p class="sub">{escape(t["period"].format(n=len(r.posts), first=first, last=last))}</p>',
        '<div class="tiles">',
        f'<div class="tile"><div class="v">{len(r.posts):,}</div><div class="k">{h["posts"]}</div></div>',
        f'<div class="tile"><div class="v">{round(r.median_views_organic):,}</div>'
        f'<div class="k">{h["median_views"]}</div></div>',
        f'<div class="tile"><div class="v">{round(r.median_engagement):,}</div>'
        f'<div class="k">{h["median_eng"]}</div></div>',
        f'<div class="tile"><div class="v">{len(r.boosted):,}</div><div class="k">{h["boosted_n"]}</div></div>',
        "</div>",
    ]

    # Top posts: one bar each, organic views only, against the biggest one.
    out.append(f"<h3>{escape(t['top'])}</h3><div class=\"bars\">")
    peak = max((p.views_organic for p in r.top), default=0)
    for p in r.top:
        times = escape(t["times"].format(x=p.views_organic / base))
        tip = f"{p.published_at:%Y-%m-%d} · {p.views_organic:,} · {times}"
        out.append(
            f'<div class="bar-row" title="{escape(tip, quote=True)}">'
            f'<div class="bar-label"><span class="t">{p.published_at:%m/%d} · {_link(p.headline, p.url)}</span>'
            f'<span class="n">{p.views_organic:,} · {times}</span></div>'
            f'<div class="track"><div class="seg organic" style="width:{_pct(p.views_organic, peak)}"></div></div>'
            "</div>"
        )
    out.append("</div>")

    # Boosted posts: organic and paid views side by side in one bar.
    if r.boosted:
        out.append(f"<h3>{escape(t['boosted'])}</h3>")
        out.append(f'<div class="legend"><span><i style="background:var(--organic)"></i>{h["organic"]}</span>'
                   f'<span><i style="background:var(--paid)"></i>{h["paid"]}</span></div><div class="bars">')
        peak = max(p.views for p in r.boosted)
        for p in r.boosted:
            line = escape(t["boosted_line"].format(share=p.views_boosted / p.views if p.views else 0, views=p.views))
            tip = f"{h['organic']} {p.views_organic:,} · {h['paid']} {p.views_boosted:,}"
            out.append(
                f'<div class="bar-row" title="{escape(tip, quote=True)}">'
                f'<div class="bar-label"><span class="t">{p.published_at:%m/%d} · {_link(p.headline, p.url)}</span>'
                f'<span class="n">{line}</span></div>'
                f'<div class="track"><div class="seg organic" style="width:{_pct(p.views_organic, peak)}"></div>'
                f'<div class="seg paid" style="width:{_pct(p.views_boosted, peak)}"></div></div>'
                "</div>"
            )
        out.append("</div>")

    # Posts per month: a small column chart with the count on each column.
    out.append(f"<h3>{escape(t['months'])}</h3><div class=\"months\">")
    most = max(r.per_month.values(), default=1)
    for m, n in r.per_month.items():
        out.append(f'<div class="month" title="{m}: {n}"><span class="c">{n}</span>'
                   f'<div class="col" style="height:{_pct(n, most)}"></div></div>')
    out.append('</div><div class="month-axis">')
    out += [f"<span>{m[2:]}</span>" for m in r.per_month]
    out.append("</div>")

    if any(k != "?" for k in r.by_type):
        out.append(f"<h3>{escape(t['types'])}</h3><ul class=\"plain\">")
        out += [f"<li>{escape(k)}: {escape(t['types_line'].format(n=n, views=round(v)))}</li>"
                for k, (n, v) in r.by_type.items()]
        out.append("</ul>")

    out.append(f"<h3>{escape(t['gaps'])}</h3><ul class=\"plain\">")
    lines = [t["gap_line"].format(days=g.days, start=g.start, end=g.end) for g in r.gaps[:5]]
    out += [f"<li>{escape(x)}</li>" for x in lines] or [f"<li>{escape(t['no_gaps'].format(d=gap_days))}</li>"]
    out.append("</ul>")

    # Every post, as a table: the same numbers without needing the charts.
    out.append(f"<details><summary>{escape(h['all_posts'].format(n=len(r.posts)))}</summary>"
               '<div class="table-wrap"><table><thead><tr>'
               f'<th>{h["col_date"]}</th><th>{h["col_title"]}</th><th>{h["col_type"]}</th>'
               f'<th class="num">{h["col_views"]}</th><th class="num">{h["col_vs"]}</th>'
               f'<th class="num">{h["col_eng"]}</th></tr></thead><tbody>')
    for p in sorted(r.posts, key=lambda p: p.published_at, reverse=True):
        out.append(f"<tr><td class=\"num\">{p.published_at:%Y-%m-%d}</td><td>{_link(p.headline, p.url)}</td>"
                   f"<td>{escape(p.type)}</td><td class=\"num\">{p.views_organic:,}</td>"
                   f"<td class=\"num\">{p.views_organic / base:.1f}×</td>"
                   f"<td class=\"num\">{engagement(p):,}</td></tr>")
    out.append("</tbody></table></div></details>")
    return "\n".join(out)


def to_html(results: list[PlatformInsights], language: str = "en", gap_days: int = 14,
            today: datetime | None = None) -> str:
    t = TEXT.get(language, TEXT["en"])
    h = HTML_TEXT.get(language, HTML_TEXT["en"])
    made = h["made"].format(v=__version__, d=f"{today or datetime.now():%Y-%m-%d}")
    body = "\n".join(_platform(r, t, h, gap_days) for r in results)
    return (
        f'<!doctype html>\n<html lang="{h["lang"]}">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{escape(t['title'])}</title>\n<style>{CSS}</style>\n</head>\n<body>\n<main>\n"
        f"<h1>{escape(t['title'])}</h1>\n{body}\n"
        f'<p class="note">{escape(t["note"])}<br>{escape(made)}</p>\n'
        "</main>\n</body>\n</html>\n"
    )
