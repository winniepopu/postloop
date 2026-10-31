"""Optional settings, loaded from a TOML file.

postloop works without a config file: columns are found by name and platform
exports are detected automatically. A config is for when your sheet uses
column names postloop does not know, or to teach it your community's words.
See examples/pycontw/postloop.toml for a full example.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from datetime import datetime, timezone, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_DONE = ("已發布", "已發佈", "published", "posted", "done", "完成")


def zone(name: str) -> ZoneInfo:
    """A timezone by IANA name, with a readable error for a typo like "Asia/Taipe"."""
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as e:
        raise ValueError(f"Unknown timezone {name!r}. Use an IANA name such as \"Asia/Taipei\".") from e


@dataclass
class Config:
    timezone: str | None = None  # IANA name, e.g. "Asia/Taipei". None: this computer's timezone
    worksheet: str | None = None  # None: the first sheet that looks like a calendar
    header_row: int | None = None  # 1-based. None: found automatically
    # Calendar column names: date, title, status, team, actual_time, url, platforms.
    # Leave out any that postloop finds by itself.
    columns: dict[str, str] = field(default_factory=dict)
    # Checkbox column -> platform. Empty: recognized by name (FB, IG, LinkedIn, X, Threads ...).
    platforms: dict[str, str] = field(default_factory=dict)
    done_statuses: list[str] = field(default_factory=lambda: list(DEFAULT_DONE))
    primary_platform: str | None = None  # whose time and link are written back. None: first available
    language: str = "en"  # summary language: "en" or "zh-TW"
    export_timezone: str | None = None  # override the timezone platform exports are written in
    # Word in the calendar -> phrase likely to appear in the post, e.g. shorts = "interview".
    synonyms: dict[str, str] = field(default_factory=dict)

    @property
    def tz(self) -> tzinfo:
        if self.timezone:
            return zone(self.timezone)
        return datetime.now().astimezone().tzinfo or timezone.utc

    def is_done(self, status: str) -> bool:
        return status.strip().lower() in {s.lower() for s in self.done_statuses}


def load_config(path: str | Path | None) -> Config:
    if path is None:
        return Config()
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    known = set(Config.__dataclass_fields__)
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"Unknown settings in {path}: {sorted(unknown)}")
    return Config(**data)
