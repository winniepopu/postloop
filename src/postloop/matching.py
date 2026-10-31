"""Match planned posts (the calendar) to published posts (the platforms).

Dates alone are not enough: posts often go out a day or two late, and
several posts can share a date. So each candidate pair gets a score:

    score = text similarity  +  number bonus  -  lateness penalty

and pairs are assigned greedily, best score first, so a published post is
never claimed by two calendar rows.

Text similarity weighs each character pair by how rare it is among the posts
(like TF-IDF): "PyCon" and "Python" appear in every post of a Python
community, so sharing them says little; sharing "高見龍" or "Sprints" says a lot.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable, Mapping

from .models import Match, PlannedPost, PublishedPost

# How far from the planned date a post may land and still be considered.
EARLIEST_DAYS = -1
LATEST_DAYS = 7
MIN_SCORE = 0.25
LATENESS_PENALTY = 0.02  # per day
FALLBACK_DAYS = 1
MIN_POSTS_FOR_WEIGHTS = 10  # too few posts to tell common words from rare ones

_PARENS = re.compile(r"\(.*?\)|（.*?）")
_PART = re.compile(r"part\s*(\d+)", re.IGNORECASE)
_ORDINAL = re.compile(
    r"(?:#|\bpart\b|\bday\b)\s*(\d+)|第\s*([一二三四五六七八九十\d]+)\s*[天日週次波篇]",
    re.IGNORECASE,
)
_CHINESE_DIGITS = {c: i for i, c in enumerate("一二三四五六七八九十", start=1)}


def clean_topic(topic: str) -> str:
    """Drop notes like "(圖: 行銷組, 文: 議程組)"; read "Part 2" as "#2" too."""
    text = _PARENS.sub(" ", topic)
    text = _PART.sub(lambda m: f"part {m.group(1)} #{m.group(1)}", text)
    return text.strip()


def topic_variants(topic: str, synonyms: Mapping[str, str] | None = None) -> list[str]:
    """The topic itself, plus any synonym phrases it triggers.

    Synonyms bridge the words people use in the calendar and the words that
    end up in the post, e.g. a calendar row saying "shorts" is posted as "專訪".
    Each variant is scored on its own, so a synonym never dilutes the topic.
    """
    cleaned = clean_topic(topic)
    variants = [cleaned]
    for word, phrase in (synonyms or {}).items():
        if word.lower() in cleaned.lower():
            variants.append(phrase)
    return variants


def bigrams(text: str) -> set[str]:
    """Character bigrams: works for Chinese and English without a tokenizer."""
    text = re.sub(r"\s+", "", text.lower())
    return {text[i : i + 2] for i in range(len(text) - 1)}


HEAD_CHARS = 200  # the start of a post says what it is about; the rest is details


def bigram_weights(messages: Iterable[str]) -> dict[str, float]:
    """Rarer character pairs weigh more (square root of the IDF, so no pair dominates)."""
    docs = [bigrams(m[:HEAD_CHARS]) for m in messages]
    counts = Counter(b for d in docs for b in d)
    n = len(docs)
    return {b: math.sqrt(math.log(1 + n / c)) for b, c in counts.items()}


def text_similarity(topic: str, message: str, weights: Mapping[str, float] | None = None) -> float:
    """Weighted share of the topic's bigrams found in the start of the post.

    A topic word that appears in no post at all gets the highest weight: it is
    as rare as a word can be, and a post that misses it is probably not this one.
    """
    wanted = bigrams(topic)
    if not wanted:
        return 0.0
    found = wanted & bigrams(message[:HEAD_CHARS])
    if weights:
        rarest = max(weights.values())
        weigh = lambda b: weights.get(b, rarest)  # noqa: E731
    else:
        weigh = lambda b: 1.0  # noqa: E731
    return sum(map(weigh, found)) / sum(map(weigh, wanted))


def ordinals(text: str) -> set[int]:
    """Sequence numbers in a text: "#2", "Part 2", "Day 2" and "第二天" all give 2."""
    found = set()
    for digits, chinese in _ORDINAL.findall(text):
        value = digits or chinese
        found.add(int(value) if value.isdigit() else _CHINESE_DIGITS.get(value, 0))
    return found - {0}


def number_bonus(topic: str, message: str, head_chars: int = 120) -> float:
    """Reward "Part 2" meeting "#2"; punish "#3" or "第三天" when the topic says 2.

    Series posts (議程宣傳 Part 1..5, Day 1/Day 2) share almost all their words,
    so the sequence number is what tells them apart.
    """
    wanted = ordinals(topic)
    seen = ordinals(message[:head_chars])
    if wanted and seen:
        return 0.15 if wanted & seen else -0.3
    return 0.0


def score(
    planned: PlannedPost,
    post: PublishedPost,
    synonyms: Mapping[str, str] | None = None,
    weights: Mapping[str, float] | None = None,
) -> float | None:
    """Score one pair, or None when the dates are too far apart."""
    days = (post.published_at.date() - planned.planned_date).days
    if not EARLIEST_DAYS <= days <= LATEST_DAYS:
        return None
    variants = topic_variants(planned.topic, synonyms)
    similarity = max(text_similarity(v, post.message, weights) for v in variants)
    return similarity + number_bonus(variants[0], post.message) - LATENESS_PENALTY * abs(days)


def match_posts(
    planned: Iterable[PlannedPost],
    published: Iterable[PublishedPost],
    platform: str,
    synonyms: Mapping[str, str] | None = None,
    min_score: float = MIN_SCORE,
) -> list[Match]:
    """One-to-one matches for a single platform.

    Calendar rows are considered when they tick this platform, or when the
    calendar does not say where posts go. Rows that tick no platform at all
    (e.g. stories) are skipped.
    """
    rows = [p for p in planned if p.wants(platform)]
    posts = [p for p in published if p.platform == platform and p.has_text]
    weights = bigram_weights(p.message for p in posts) if len(posts) >= MIN_POSTS_FOR_WEIGHTS else None

    candidates: list[tuple[float, PlannedPost, PublishedPost]] = []
    for row in rows:
        for post in posts:
            s = score(row, post, synonyms, weights)
            if s is not None and s >= min_score:
                candidates.append((s, row, post))

    candidates.sort(key=lambda c: c[0], reverse=True)
    taken_rows: set[int] = set()
    taken_posts: set[str] = set()
    matches: list[Match] = []
    for s, row, post in candidates:
        if row.row in taken_rows or post.post_id in taken_posts:
            continue
        taken_rows.add(row.row)
        taken_posts.add(post.post_id)
        matches.append(Match(row, post, round(s, 3)))

    # Fallback: the text says nothing in common, but exactly one leftover post
    # went out on the planned day or the day after. Probably it, but a human
    # should confirm, so it is marked as a guess.
    for row in rows:
        if row.row in taken_rows:
            continue
        nearby = [
            p for p in posts
            if p.post_id not in taken_posts and 0 <= (p.published_at.date() - row.planned_date).days <= FALLBACK_DAYS
        ]
        if len(nearby) == 1:
            taken_rows.add(row.row)
            taken_posts.add(nearby[0].post_id)
            matches.append(Match(row, nearby[0], 0.0, guess=True))
    return sorted(matches, key=lambda m: m.planned.row)
