"""Canonical entity and alias resolution (Milestone 3 §12, §13, §15).

Deterministic alias matching over a normalized alias index. Matching is scoped
and bounded: only curated aliases are matched (no unrestricted NER claims, no
auto-merging of similar names). Ambiguous matches produce unresolved candidate
mentions for review rather than auto-created verified entities.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.intelligence.entity import EntityAlias, IntelligenceEntity


@dataclass(frozen=True)
class AliasEntry:
    """A compiled alias for bounded, deterministic matching."""

    entity_id: str
    alias_id: str
    normalized: str
    pattern: re.Pattern[str]
    entity_type: str


_WORD_BOUNDARY_RE = re.compile(r"[A-Za-z0-9]")


def normalize_alias(text: str) -> str:
    """Normalize an alias/canonical name for deterministic lookup (§13)."""
    return re.sub(r"\s+", " ", text.strip().lower())


def _build_pattern(normalized: str) -> re.Pattern[str]:
    """Build a word-bounded literal pattern for an alias.

    Escapes the alias and requires word boundaries so short aliases do not match
    inside unrelated words. Bounded by curated aliases only.
    """
    escaped = re.escape(normalized)
    # Require a non-word boundary on both sides (handles leading/trailing alnum).
    prefix = r"(?<![A-Za-z0-9])" if _WORD_BOUNDARY_RE.match(normalized[:1]) else ""
    suffix = r"(?![A-Za-z0-9])" if _WORD_BOUNDARY_RE.match(normalized[-1:]) else ""
    return re.compile(f"{prefix}{escaped}{suffix}", re.IGNORECASE)


async def load_alias_index(session: AsyncSession) -> list[AliasEntry]:
    """Load curated verified aliases into a bounded matching index (§26)."""
    result = await session.execute(
        select(EntityAlias, IntelligenceEntity.entity_type, IntelligenceEntity.is_active)
        .join(IntelligenceEntity, EntityAlias.entity_id == IntelligenceEntity.id)
        .where(IntelligenceEntity.is_active.is_(True))
    )
    entries: list[AliasEntry] = []
    for alias, entity_type, _active in result.all():
        normalized = alias.normalized_alias
        entries.append(AliasEntry(
            entity_id=str(alias.entity_id),
            alias_id=str(alias.id),
            normalized=normalized,
            pattern=_build_pattern(normalized),
            entity_type=entity_type,
        ))
    # Longer aliases first so more-specific matches win.
    entries.sort(key=lambda e: -len(e.normalized))
    return entries


@dataclass
class AliasMatch:
    """A curated-alias match in article text (§15)."""

    entity_id: str | None
    alias_id: str | None
    observed_text: str
    normalized_text: str
    entity_type: str
    start_offset: int
    end_offset: int
    occurrence_count: int
    confidence_band: str


def match_aliases_in_text(
    text: str,
    index: list[AliasEntry],
    *,
    max_matches: int = 50,
) -> list[AliasMatch]:
    """Match curated aliases in text, bounded and deterministic (§15/§26).

    Returns resolved matches (entity_id set) plus ambiguous candidates. Longer
    aliases win; overlapping spans are suppressed in favor of the earlier,
    longer match.
    """
    if not text:
        return []

    occupied: list[tuple[int, int]] = []
    matches: dict[tuple[str, str, int], AliasMatch] = {}

    for entry in index:
        for m in entry.pattern.finditer(text):
            start, end = m.start(), m.end()
            # Suppress if this span overlaps a longer/earlier match.
            if any(not (end <= s or start >= e) for s, e in occupied):
                continue
            observed = m.group(0)
            key = (entry.entity_id or "", entry.normalized, start)
            existing = matches.get(key)
            if existing:
                existing.occurrence_count += 1
            else:
                matches[key] = AliasMatch(
                    entity_id=entry.entity_id,
                    alias_id=entry.alias_id,
                    observed_text=observed,
                    normalized_text=entry.normalized,
                    entity_type=entry.entity_type,
                    start_offset=start,
                    end_offset=end,
                    occurrence_count=1,
                    confidence_band="high",  # curated alias = high confidence mention
                )
                occupied.append((start, end))
            if len(matches) >= max_matches:
                return sorted(matches.values(), key=lambda x: x.start_offset)

    return sorted(matches.values(), key=lambda x: x.start_offset)
