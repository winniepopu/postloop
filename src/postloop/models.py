"""Plain data types shared by every part of postloop."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

ANY_PLATFORM = "*"  # a calendar row that does not say where it will be posted

# Texts platforms fill in by themselves; they say nothing about the post.
PLACEHOLDER_TEXTS = (
    "no message found",
    "你的 reel", "your reel",
    "更新了封面相片", "updated their cover photo", "updated its cover photo",
    "更新了大頭貼照", "updated their profile picture", "updated its profile picture",
)


@dataclass
class PlannedPost:
    """One row of the post calendar: a post somebody asked for."""

    row: int  # 1-based row in the sheet, used when writing results back
    planned_date: date
    topic: str
    team: str = ""
    status: str = ""
    platforms: set[str] = field(default_factory=lambda: {ANY_PLATFORM})
    actual_time: str = ""  # what the sheet already says, if anything
    url: str = ""

    def wants(self, platform: str) -> bool:
        return ANY_PLATFORM in self.platforms or platform in self.platforms


@dataclass
class PublishedPost:
    """A post that actually went out, with its latest metrics."""

    post_id: str
    platform: str
    published_at: datetime  # timezone-aware, in the community's timezone
    message: str
    reactions: int = 0
    comments: int = 0
    shares: int = 0
    views: int = 0
    url: str = ""
    has_time: bool = True  # False when the source only gives a date (LinkedIn)
    views_boosted: int = 0  # views that came from paid promotion (Meta exports only)
    reach: int = 0
    type: str = ""  # photo, video, link ... as the platform names it

    @property
    def views_organic(self) -> int:
        return max(self.views - self.views_boosted, 0)

    @property
    def boosted(self) -> bool:
        return self.views_boosted > 0

    @property
    def headline(self) -> str:
        """First non-empty line of the post, trimmed for display."""
        for line in self.message.splitlines():
            if line.strip():
                return line.strip()[:60]
        return "(no text)"

    @property
    def has_text(self) -> bool:
        text = self.message.strip().rstrip("。.!！").lower()
        return bool(text) and not any(text == p or text.endswith(p) for p in PLACEHOLDER_TEXTS)

    def timestamp(self) -> str:
        fmt = "%Y-%m-%d %H:%M" if self.has_time else "%Y-%m-%d"
        return self.published_at.strftime(fmt)


@dataclass
class Match:
    planned: PlannedPost
    post: PublishedPost
    score: float
    guess: bool = False  # matched by date only; worth a human look

    @property
    def days_late(self) -> int:
        return (self.post.published_at.date() - self.planned.planned_date).days
