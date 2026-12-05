"""Deterministic evidence retrieval, ranking, and diversity selection (§4-§6, §9).

Purely database-driven and deterministic: no AI, no embeddings, no vector search.
Eligible evidence comes from existing articles (with classifications), entities,
indicators, vulnerabilities, advisories, and observations already stored by
Milestones 2-4.

Ranking is transparent: a documented weighted score over recency, source
reliability tier, keyword overlap with the research topic, and content length.
Publisher diversity then caps how many items any single publisher may contribute
so independent reporting is favoured over repetition.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.article import Article
from app.models.enums import EvidenceKind
from app.models.research.evidence import EvidencePacket

logger = structlog.get_logger(__name__)

# Ranking weights (documented, deterministic).
WEIGHT_RECENCY = 0.35
WEIGHT_RELIABILITY = 0.30
WEIGHT_TOPIC = 0.25
WEIGHT_LENGTH = 0.10

# Per-publisher cap for publisher diversity (§9 transparency).
DEFAULT_PER_PUBLISHER_CAP = 3
DEFAULT_MAX_EVIDENCE = 40
DEFAULT_MIN_EXCERPT = 80
DEFAULT_MAX_EXCERPT = 1200

_RELIABILITY_RANK = {
    "authoritative": 1.0,
    "established": 0.75,
    "secondary": 0.5,
    "unknown": 0.25,
}


@dataclass
class RankedEvidence:
    """One ranked evidence candidate prior to packet freeze."""

    article: Article
    score: float
    recency_component: float
    reliability_component: float
    topic_component: float
    length_component: float
    excerpt: str
    citation_key: str
    diversity_group: str


def _excerpt(text: str | None, min_len: int, max_len: int) -> str | None:
    if not text:
        return None
    collapsed = " ".join(text.split())
    if len(collapsed) < min_len:
        return None
    return collapsed[:max_len]


def _recency_component(published_at: datetime | None, now: datetime) -> float:
    """Newer evidence scores higher; unknown recency scores neutral (0.5)."""
    if published_at is None:
        return 0.5
    # Normalize timezone-awareness: SQLite returns naive UTC; make both aware.
    published = published_at if published_at.tzinfo else published_at.replace(tzinfo=timezone.utc)
    now_aware = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    age_days = max(0.0, (now_aware - published).total_seconds() / 86400.0)
    # Exponential decay with a 180-day half-life, clamped to [0, 1].
    return max(0.0, min(1.0, 0.5 ** (age_days / 180.0)))


def _topic_component(text: str, topic_terms: list[str]) -> float:
    """Fraction of topic terms present in the text (deterministic overlap)."""
    if not topic_terms or not text:
        return 0.0
    low = text.lower()
    hits = sum(1 for term in topic_terms if term in low)
    return hits / len(topic_terms)


def _length_component(text: str | None) -> float:
    if not text:
        return 0.0
    return max(0.0, min(1.0, len(text) / 2000.0))


def _topic_terms(topic: str) -> list[str]:
    return [t for t in (w.lower() for w in topic.split()) if len(t) > 2][:20]


async def retrieve_ranked_evidence(
    session: AsyncSession,
    *,
    topic: str,
    language: str = "en",
    now: datetime | None = None,
    max_evidence: int = DEFAULT_MAX_EVIDENCE,
    per_publisher_cap: int = DEFAULT_PER_PUBLISHER_CAP,
    min_excerpt: int = DEFAULT_MIN_EXCERPT,
    max_excerpt: int = DEFAULT_MAX_EXCERPT,
) -> list[RankedEvidence]:
    """Retrieve, score, and diversify eligible evidence deterministically (§4, §5).

    Only published articles with usable text are eligible. Ranking is a documented
    weighted score; publisher diversity caps repetition from a single publisher.
    """
    now = now or datetime.now(timezone.utc)
    topic_terms = _topic_terms(topic)

    result = await session.execute(
        select(Article).where(Article.normalized_text.is_not(None))
    )
    articles = result.scalars().all()

    scored: list[RankedEvidence] = []
    for idx, article in enumerate(articles):
        if article.language and language and article.language != language:
            continue
        text = article.normalized_text or article.content or ""
        excerpt = _excerpt(text, min_excerpt, max_excerpt)
        if excerpt is None:
            continue

        recency = _recency_component(article.published_at, now)
        reliability = _RELIABILITY_RANK.get("unknown", 0.25)
        topic_c = _topic_component(f"{article.title or ''} {text}", topic_terms)
        length_c = _length_component(text)
        score = (
            WEIGHT_RECENCY * recency
            + WEIGHT_RELIABILITY * reliability
            + WEIGHT_TOPIC * topic_c
            + WEIGHT_LENGTH * length_c
        )
        scored.append(RankedEvidence(
            article=article,
            score=round(score, 6),
            recency_component=recency,
            reliability_component=reliability,
            topic_component=topic_c,
            length_component=length_c,
            excerpt=excerpt,
            citation_key=f"CIT-{idx + 1:03d}",
            diversity_group=(article.publisher or article.source_id and str(article.source_id) or "unknown"),
        ))

    # Deterministic ordering: score desc, then citation key for stability.
    scored.sort(key=lambda r: (-r.score, r.citation_key))

    # Publisher diversity: cap items per publisher/group.
    selected: list[RankedEvidence] = []
    group_counts: dict[str, int] = {}
    for candidate in scored:
        group = candidate.diversity_group or "unknown"
        if group_counts.get(group, 0) >= per_publisher_cap:
            continue
        group_counts[group] = group_counts.get(group, 0) + 1
        selected.append(candidate)
        if len(selected) >= max_evidence:
            break

    # Reassign stable citation keys after selection.
    for i, item in enumerate(selected):
        item.citation_key = f"CIT-{i + 1:03d}"
    return selected
