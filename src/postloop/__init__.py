"""postloop: plan, check and learn from your community's social media posts."""

from importlib.metadata import PackageNotFoundError, version

from .adapters import load_many, load_posts
from .bootstrap import draft_calendar
from .config import Config, load_config
from .insights import analyze
from .matching import match_posts
from .models import Match, PlannedPost, PublishedPost
from .notify import format_summary, send_discord
from .plan import Calendar, load_calendar, rows_to_calendar
from .reconcile import Report, reconcile

try:
    __version__ = version("postloop")  # the one version number lives in pyproject.toml
except PackageNotFoundError:  # running from a source checkout that was never installed
    __version__ = "0.0.0"

__all__ = [
    "Calendar",
    "Config",
    "Match",
    "PlannedPost",
    "PublishedPost",
    "Report",
    "analyze",
    "draft_calendar",
    "format_summary",
    "load_calendar",
    "load_config",
    "load_many",
    "load_posts",
    "match_posts",
    "reconcile",
    "rows_to_calendar",
    "send_discord",
]
