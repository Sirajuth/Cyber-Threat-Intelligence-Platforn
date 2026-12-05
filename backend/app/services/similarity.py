"""Local, deterministic similarity-based duplicate candidate detection (§11).

No AI, embeddings, or vector database. Uses SimHash over token shingles for
content similarity plus normalized-token Jaccard for title similarity. Candidates
are stored for review, never auto-merged. Canonical pair ordering (a_id < b_id)
prevents A-B / B-A duplicates.

Thresholds and trade-offs (documented per §11):
- content_simhash_bits=64, content_threshold=0.90 hamming-similarity fraction.
- title Jaccard threshold 0.8 on 3+ char normalized tokens.
- Only articles with >= MIN_CONTENT_WORDS are compared (avoids trivial matches).
- Comparisons are bounded by recency window and language at the caller.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from simhash import Simhash

# Similarity thresholds.
MIN_CONTENT_WORDS = 50
CONTENT_SIMHASH_THRESHOLD = 0.90  # fraction of matching bits
TITLE_JACCARD_THRESHOLD = 0.80

_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")


@dataclass
class SimilarityResult:
    method: str
    score: float  # 0..1


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _shingles(text: str, size: int = 3) -> list[str]:
    tokens = _tokens(text)
    return [" ".join(tokens[i : i + size]) for i in range(max(0, len(tokens) - size + 1))]


def content_simhash(text: str) -> int:
    """Return a 64-bit SimHash of the content's token shingles."""
    features = _shingles(text)
    return Simhash(features).value


def simhash_similarity(a: int, b: int) -> float:
    """Return similarity fraction of two 64-bit SimHashes (1.0 = identical)."""
    x = a ^ b
    differing = bin(x).count("1")
    return 1.0 - (differing / 64.0)


def title_similarity(a: str | None, b: str | None) -> float:
    """Return Jaccard similarity of title tokens (0.0 if either missing)."""
    if not a or not b:
        return 0.0
    set_a = set(_tokens(a))
    set_b = set(_tokens(b))
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)


def compare_articles(
    *,
    title_a: str | None,
    title_b: str | None,
    simhash_a: int | None,
    simhash_b: int | None,
    word_count_a: int | None,
) -> SimilarityResult | None:
    """Compare two articles, returning the strongest similarity signal.

    Returns None when the pair should not be considered (below length threshold
    or below all similarity thresholds).
    """
    if (word_count_a or 0) < MIN_CONTENT_WORDS:
        return None

    best: SimilarityResult | None = None

    if simhash_a is not None and simhash_b is not None:
        score = simhash_similarity(simhash_a, simhash_b)
        if score >= CONTENT_SIMHASH_THRESHOLD:
            best = SimilarityResult(method="simhash", score=round(score, 4))

    title_score = title_similarity(title_a, title_b)
    if title_score >= TITLE_JACCARD_THRESHOLD:
        candidate = SimilarityResult(method="title_jaccard", score=round(title_score, 4))
        if best is None or candidate.score > best.score:
            best = candidate

    return best
