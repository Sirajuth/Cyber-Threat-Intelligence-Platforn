"""Similarity detection tests (Milestone 2 §11)."""

from __future__ import annotations

from app.services.similarity import (
    compare_articles,
    content_simhash,
    simhash_similarity,
    title_similarity,
)


_LONG_A = ("Ransomware group attacked a hospital network using phishing emails and "
           "stolen credentials to deploy encryptors across file servers overnight ") * 3
_LONG_B = ("Ransomware group attacked a hospital network using phishing emails and "
           "stolen credentials to deploy encryptors across file servers overnight ") * 3


def test_identical_content_simhash_equal():
    assert content_simhash(_LONG_A) == content_simhash(_LONG_B)


def test_simhash_similarity_identical():
    h = content_simhash(_LONG_A)
    assert simhash_similarity(h, h) == 1.0


def test_compare_flags_near_duplicate():
    result = compare_articles(
        title_a="Ransomware hits hospital",
        title_b="Ransomware hits hospital",
        simhash_a=content_simhash(_LONG_A),
        simhash_b=content_simhash(_LONG_B),
        word_count_a=150,
    )
    assert result is not None
    assert result.method == "simhash"


def test_compare_skips_short_content():
    result = compare_articles(
        title_a="x", title_b="x", simhash_a=1, simhash_b=1, word_count_a=5
    )
    assert result is None


def test_title_similarity_jaccard():
    assert title_similarity("CVE-2024-12345 exploited widely", "CVE-2024-12345 exploited widely") == 1.0
    assert title_similarity(None, "x") == 0.0
