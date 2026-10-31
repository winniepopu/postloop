"""Read published posts straight from the files each platform lets you download.

No ETL pipeline or API keys needed: export your posts from the platform's
dashboard and pass the file to postloop. The format is detected from the header.

Supported:
  * Meta Business Suite, Facebook content export (lifetime or daily rows)
  * Meta Business Suite, Instagram content export
  * LinkedIn page analytics, content export (.xls/.xlsx)
  * a generic CSV: platform, created_at, message, reactions, comments, shares[, post_id, url]

Headers are recognized in Traditional Chinese (verified on real exports) and
English. Exports in other languages can be added to the alias lists below.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Any
from .config import zone
from .models import PublishedPost
from .tabular import column_index, find_header, read_sheets

# Meta writes "發佈時間 / Publish time" in US Pacific time, not the page's timezone:
# a post published 10:10 in Taipei shows up as 19:10 the evening before.
META_EXPORT_TZ = "America/Los_Angeles"


@dataclass(frozen=True)
class Format:
    name: str
    platform: str
    signature: tuple[tuple[str, ...], ...]  # aliases that must all be present to recognize it
    fields: dict[str, tuple[str, ...]]  # our field -> header aliases
    time_formats: tuple[str, ...]
    source_tz: str | None  # timezone the export's times are written in
    has_time: bool = True
    lifetime_marker: tuple[str, ...] = ()  # value in the "date" column of lifetime rows


META_TIME = ("%m/%d/%Y %H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S")

FACEBOOK = Format(
    name="Meta Business Suite (Facebook)",
    platform="facebook",
    signature=(("粉絲專頁編號", "Page ID"), ("發佈時間", "Publish time"), ("貼文編號", "Post ID")),
    fields={
        "id": ("貼文編號", "Post ID"),
        "title": ("標題", "Title"),
        "text": ("說明", "Description"),
        "time": ("發佈時間", "Publish time"),
        "url": ("永久連結", "Permalink"),
        "reactions": ("心情數", "Reactions"),
        "comments": ("留言", "Comments"),
        "shares": ("分享", "Shares"),
        "views": ("觀看次數", "瀏覽次數", "Views"),
        "views_boosted": ("來自加強推廣的貼文的觀看次數", "Views from boosted posts"),
        "reach": ("觸及人數", "Reach"),
        "type": ("貼文類型", "Post type"),
        "date": ("日期", "Date"),
    },
    time_formats=META_TIME,
    source_tz=META_EXPORT_TZ,
    lifetime_marker=("總期間", "Lifetime"),
)

INSTAGRAM = Format(
    name="Meta Business Suite (Instagram)",
    platform="instagram",
    signature=(("帳號用戶名稱", "Account username"), ("發佈時間", "Publish time"), ("貼文編號", "Post ID")),
    fields={
        "id": ("貼文編號", "Post ID"),
        "text": ("說明", "Description"),
        "time": ("發佈時間", "Publish time"),
        "url": ("永久連結", "Permalink"),
        "reactions": ("按讚數", "Likes"),
        "comments": ("留言數", "Comments"),
        "shares": ("分享", "Shares"),
        "views": ("瀏覽次數", "Views"),
        "reach": ("觸及人數", "Reach"),
        "type": ("貼文類型", "Post type"),
        "date": ("日期", "Date"),
    },
    time_formats=META_TIME,
    source_tz=META_EXPORT_TZ,
    lifetime_marker=("總期間", "Lifetime"),
)

LINKEDIN = Format(
    name="LinkedIn content export",
    platform="linkedin",
    signature=(("貼文連結", "Post link"), ("建立日期", "Created date")),
    fields={
        "text": ("貼文標題", "Post title"),
        "time": ("建立日期", "Created date"),
        "url": ("貼文連結", "Post link"),
        "reactions": ("讚", "Likes", "Reactions"),
        "comments": ("回應", "Comments"),
        "shares": ("轉發", "Reposts", "Shares"),
        "views": ("曝光次數", "Impressions"),
    },
    time_formats=("%m/%d/%Y", "%Y-%m-%d"),
    source_tz="UTC",  # stated in the export: "所有日期和時間皆為 UTC 時區"
    has_time=False,
)

GENERIC = Format(
    name="generic CSV",
    platform="",  # read from the "platform" column
    signature=(("platform",), ("created_at", "published_at"), ("message", "text")),
    fields={
        "platform": ("platform",),
        "id": ("post_id", "id"),
        "text": ("message", "text"),
        "time": ("created_at", "published_at"),
        "url": ("url", "permalink"),
        "reactions": ("reactions", "likes"),
        "comments": ("comments",),
        "shares": ("share", "shares"),
        "views": ("views", "impressions"),
    },
    time_formats=(),  # ISO 8601
    source_tz=None,  # naive times are taken as local; "Z" or offsets are respected
)

FORMATS = (FACEBOOK, INSTAGRAM, LINKEDIN, GENERIC)


def detect(rows: Sequence[Sequence[Any]]) -> tuple[Format, int] | None:
    """Which export this is, and where its header row is."""
    for fmt in FORMATS:
        header = find_header(rows, fmt.signature)
        if header is not None:
            return fmt, header
    return None


def _number(value: Any) -> int:
    try:
        return int(float(str(value).replace(",", "")))
    except (TypeError, ValueError):
        return 0


def _parse_time(value: Any, fmt: Format, local: tzinfo, source_tz: str | None) -> datetime:
    if isinstance(value, datetime):
        moment = value
    elif isinstance(value, (int, float)):  # spreadsheet serial date
        moment = datetime(1899, 12, 30) + timedelta(days=float(value))
    else:
        text = str(value).strip()
        moment = None
        for pattern in fmt.time_formats:
            try:
                moment = datetime.strptime(text, pattern)
                break
            except ValueError:
                continue
        if moment is None:
            moment = datetime.fromisoformat(text.replace("Z", "+00:00").replace(" UTC", "+00:00"))
    if moment.tzinfo is None:
        name = source_tz or fmt.source_tz
        moment = moment.replace(tzinfo=zone(name) if name else local)
    return moment.astimezone(local)


def parse(rows: Sequence[Sequence[Any]], fmt: Format, header_index: int, local: tzinfo,
          source_tz: str | None = None) -> list[PublishedPost]:
    header = rows[header_index]
    col = {name: column_index(header, aliases) for name, aliases in fmt.fields.items()}

    def get(row: Sequence[Any], name: str) -> Any:
        i = col.get(name)
        return row[i] if i is not None and i < len(row) and row[i] is not None else ""

    posts: dict[str, PublishedPost] = {}
    for n, row in enumerate(rows[header_index + 1:]):
        if not any(str(c).strip() for c in row if c is not None) or not str(get(row, "time")).strip():
            continue
        title, text = str(get(row, "title")), str(get(row, "text"))
        message = max(title, text, key=len)  # Facebook puts the text in either column
        post_id = str(get(row, "id")).strip() or str(get(row, "url")).strip() or f"row-{n}"
        is_daily = bool(fmt.lifetime_marker) and str(get(row, "date")).strip() not in fmt.lifetime_marker

        if post_id in posts:
            # Daily exports repeat each post once per day: add the days up.
            if is_daily:
                p = posts[post_id]
                p.reactions += _number(get(row, "reactions"))
                p.comments += _number(get(row, "comments"))
                p.shares += _number(get(row, "shares"))
                p.views += _number(get(row, "views"))
                p.views_boosted += _number(get(row, "views_boosted"))
            continue

        posts[post_id] = PublishedPost(
            post_id=post_id,
            platform=(str(get(row, "platform")).strip().lower() if not fmt.platform else fmt.platform),
            published_at=_parse_time(get(row, "time"), fmt, local, source_tz),
            message=message,
            reactions=_number(get(row, "reactions")),
            comments=_number(get(row, "comments")),
            shares=_number(get(row, "shares")),
            views=_number(get(row, "views")),
            url=str(get(row, "url")).strip(),
            has_time=fmt.has_time,
            views_boosted=_number(get(row, "views_boosted")),
            reach=_number(get(row, "reach")),
            type=str(get(row, "type")).strip(),
        )
    return list(posts.values())


@dataclass
class LoadedFile:
    path: Path
    format: Format
    sheet: str
    posts: list[PublishedPost]


def load_posts(path: str | Path, local: tzinfo | None = None, source_tz: str | None = None) -> LoadedFile:
    """Read one export file, whatever platform it came from."""
    local = local or datetime.now().astimezone().tzinfo or timezone.utc
    for sheet, rows in read_sheets(path).items():
        found = detect(rows)
        if found:
            fmt, header = found
            return LoadedFile(Path(path), fmt, sheet, parse(rows, fmt, header, local, source_tz))
    raise ValueError(
        f"{Path(path).name}: not a recognized export. Supported: "
        + ", ".join(f.name for f in FORMATS)
        + ". For anything else, make a CSV with columns platform, created_at, message, reactions."
    )


def load_many(paths: Sequence[str | Path], local: tzinfo | None = None, source_tz: str | None = None,
              on_file: Callable[[LoadedFile], None] | None = None) -> list[PublishedPost]:
    """Read several exports. A post exported twice (overlapping date ranges) is kept once."""
    seen: dict[tuple[str, str], PublishedPost] = {}
    for path in paths:
        loaded = load_posts(path, local, source_tz)
        if on_file:
            on_file(loaded)
        for post in loaded.posts:
            seen.setdefault((post.platform, post.post_id), post)
    return list(seen.values())
