"""Compare the plan with what actually happened, and list what needs attention.

postloop fills in facts (when a post went out, its link) but leaves decisions
to people: a status that looks out of date is reported, never changed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from .config import Config
from .matching import LATEST_DAYS, match_posts
from .models import Match, PlannedPost, PublishedPost
from .plan import Calendar

REVIEW_SCORE = 0.3  # matches below this are listed for a human to check
DUPLICATE_WINDOW = timedelta(hours=3)
PLATFORM_PREFERENCE = ("facebook", "instagram", "linkedin", "twitter", "threads")


@dataclass
class CellUpdate:
    row: int
    column: str  # header text of the column in the sheet
    value: str


@dataclass
class Report:
    planned: list[PlannedPost]
    matches: dict[str, list[Match]]  # platform -> matches
    primary_platform: str | None = None
    updates: list[CellUpdate] = field(default_factory=list)
    stale_status: list[tuple[PlannedPost, Match]] = field(default_factory=list)
    overdue: list[PlannedPost] = field(default_factory=list)
    needs_review: list[Match] = field(default_factory=list)
    unplanned: list[PublishedPost] = field(default_factory=list)
    duplicates: list[tuple[PublishedPost, PublishedPost]] = field(default_factory=list)
    missing_columns: list[str] = field(default_factory=list)  # columns we could have filled

    def matches_for(self, row: int) -> list[Match]:
        return [m for ms in self.matches.values() for m in ms if m.planned.row == row]

    def best_match(self, row: int) -> Match | None:
        """The primary platform's match for a row, else the earliest one."""
        found = self.matches_for(row)
        if not found:
            return None
        primary = [m for m in found if m.post.platform == self.primary_platform]
        return primary[0] if primary else min(found, key=lambda m: m.post.published_at)


def choose_primary(posts: list[PublishedPost], preferred: str | None) -> str | None:
    available = {p.platform for p in posts}
    if preferred:
        return preferred
    for platform in PLATFORM_PREFERENCE:
        if platform in available:
            return platform
    return min(available) if available else None


def reconcile(calendar: Calendar, posts: list[PublishedPost], config: Config, today: date | None = None) -> Report:
    today = today or date.today()
    planned = calendar.planned
    platforms = sorted({p.platform for p in posts})
    report = Report(
        planned=planned,
        matches={p: match_posts(planned, posts, p, config.synonyms) for p in platforms},
        primary_platform=choose_primary(posts, config.primary_platform),
    )
    time_col, url_col = calendar.column("actual_time"), calendar.column("url")
    uses_status = any(p.status for p in planned)  # an all-empty status column is not in use

    for row in planned:
        best = report.best_match(row.row)
        if best is None:
            # Only overdue if we have data for at least one platform this row is meant for.
            covered = any(row.wants(p) for p in platforms)
            if row.planned_date < today and row.platforms and covered and not config.is_done(row.status):
                report.overdue.append(row)
            continue
        if best.guess or best.score < REVIEW_SCORE:
            report.needs_review.append(best)
        if uses_status and not config.is_done(row.status):
            report.stale_status.append((row, best))
        if best.guess:
            continue  # do not write facts we are not sure about
        if time_col and not row.actual_time:
            report.updates.append(CellUpdate(row.row, time_col, best.post.timestamp()))
        if url_col and not row.url and best.post.url:
            report.updates.append(CellUpdate(row.row, url_col, best.post.url))

    if not time_col:
        report.missing_columns.append("published at")
    if not url_col:
        report.missing_columns.append("URL")
    primary = [report.primary_platform] if report.primary_platform else []
    report.unplanned = _unplanned(planned, posts, report, primary)
    report.duplicates = _duplicates(posts)
    return report


def _unplanned(planned, posts, report: Report, platforms) -> list[PublishedPost]:
    """Posts inside the calendar's time span that no calendar row explains."""
    if not planned:
        return []
    start = min(p.planned_date for p in planned) - timedelta(days=1)
    end = max(p.planned_date for p in planned) + timedelta(days=LATEST_DAYS)
    used = {(m.post.platform, m.post.post_id) for ms in report.matches.values() for m in ms}
    return sorted(
        (
            p for p in posts
            if p.platform in platforms and (p.platform, p.post_id) not in used
            and p.has_text and start <= p.published_at.date() <= end
        ),
        key=lambda p: p.published_at,
    )


def _duplicates(posts: list[PublishedPost]) -> list[tuple[PublishedPost, PublishedPost]]:
    """Same text on the same platform within a few hours: probably posted twice."""
    pairs = []
    ordered = sorted(posts, key=lambda p: (p.platform, p.published_at))
    for a, b in zip(ordered, ordered[1:]):
        if (
            a.platform == b.platform and a.has_time and b.has_time and a.has_text
            and a.message[:80] == b.message[:80]
            and b.published_at - a.published_at <= DUPLICATE_WINDOW
        ):
            pairs.append((a, b))
    return pairs
