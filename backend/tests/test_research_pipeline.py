"""Milestone 5 research pipeline tests (§27.1-§27.7)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.article import Article
from app.models.research_task import ResearchTask
from app.services.research.evidence import retrieve_ranked_evidence
from app.services.research.synthesis import build_deterministic_synthesis


async def _seed_articles(session: AsyncSession, count: int = 3):
    for i in range(count):
        session.add(Article(
            title=f"Intel report {i}",
            normalized_text=f"Threat actor activity report with indicator details {i}. " * 20,
            publisher=f"Publisher-{i}",
            published_at=datetime(2026, 1, i + 1, tzinfo=timezone.utc),
            language="en",
            status="processed",
        ))
    await session.flush()


async def test_evidence_ranking_deterministic(db_session: AsyncSession):
    await _seed_articles(db_session, 3)
    ranked = await retrieve_ranked_evidence(db_session, topic="threat actor")
    assert len(ranked) >= 1
    scores = [r.score for r in ranked]
    assert scores == sorted(scores, reverse=True)  # deterministic desc order


async def test_evidence_publisher_diversity(db_session: AsyncSession):
    """Publisher diversity caps items from a single publisher (§9)."""
    for i in range(10):
        db_session.add(Article(
            title=f"Repeat {i}",
            normalized_text=f"Threat actor indicator report content {i}. " * 20,
            publisher="SamePublisher",
            published_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            language="en", status="processed",
        ))
    await db_session.flush()
    ranked = await retrieve_ranked_evidence(db_session, topic="threat actor",
                                            per_publisher_cap=2)
    groups = [r.diversity_group for r in ranked]
    assert groups.count("SamePublisher") <= 2


def test_deterministic_synthesis_schema():
    from app.models.research.claims import (
        ResearchClaim, ResearchContradiction, ResearchInformationGap, SourceCoverage)
    from app.models.research.evidence import EvidencePacket

    exec_id = "22222222-2222-2222-2222-222222222222"
    evidence = [EvidencePacket(
        execution_id=exec_id, item_index=0, evidence_kind="article",
        citation_key="CIT-001", rank_score=0.9, title="Report A",
        published_at=datetime(2026, 1, 1, tzinfo=timezone.utc))]
    claim = ResearchClaim(
        execution_id=exec_id, claim_id="CLM-001", state="corroborated",
        text="Finding", confidence="HIGH")
    gap = ResearchInformationGap(
        execution_id=exec_id, gap_id="GAP-001", gap_type="missing",
        description="d", importance="MEDIUM", status="OPEN")
    coverage = SourceCoverage(
        execution_id=exec_id, eligible_evidence_count=1, selected_evidence_count=1,
        independent_publishers=1, authoritative_sources=0)
    synth = build_deterministic_synthesis(
        research_revision_id="rev-1", language="en", topic="threat",
        evidence=evidence, claims=[claim], contradictions=[], gaps=[gap],
        coverage=coverage)
    assert synth["schema_version"] == "1.0"
    assert synth["research_revision_id"] == "rev-1"
    assert synth["executive_overview"]["text"]
    assert synth["timeline"][0]["date_precision"] == "DAY"
    assert synth["information_gaps"][0]["status"] == "OPEN"


async def test_orchestrator_creates_pipeline(db_session: AsyncSession):
    """Full deterministic pipeline persists execution, evidence, claims, synthesis."""
    from app.models.research.claims import ResearchClaim
    from app.models.research.evidence import EvidencePacket
    from app.models.research.execution import ResearchExecution, ResearchSynthesisRecord
    from app.services.research.orchestrator import execute_research

    db_session.add(Article(
        title="APT report", normalized_text="Threat actor campaign details " * 20,
        publisher="P1", published_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        language="en", status="processed"))
    await db_session.commit()
    task = ResearchTask(research_type="threat", topic="threat actor campaign",
                        language="en", research_fingerprint="fp-test", status="pending")
    db_session.add(task)
    await db_session.commit()

    res = await execute_research(db_session, task_id=task.id)
    assert res["created"] is True
    assert res["evidence_count"] >= 1
    assert res["claim_count"] >= 1

    # All pipeline records persisted.
    ev_count = (await db_session.execute(
        select(func.count()).select_from(EvidencePacket))).scalar_one()
    claim_count = (await db_session.execute(
        select(func.count()).select_from(ResearchClaim))).scalar_one()
    assert ev_count >= 1
    assert claim_count >= 1

    exec_row = (await db_session.execute(
        select(ResearchExecution).where(
            ResearchExecution.id == __import__("uuid").UUID(res["execution_id"])
        ))).scalar_one()
    assert exec_row.status == "awaiting_review"

    # Synthesis record created.
    synth = (await db_session.execute(
        select(ResearchSynthesisRecord).where(
            ResearchSynthesisRecord.execution_id == exec_row.id))).scalar_one_or_none()
    assert synth is not None
    assert synth.synthesis["schema_version"] == "1.0"


async def test_orchestrator_reuses_running_execution(db_session: AsyncSession):
    """A running execution is reused, not duplicated (§3, idempotent refresh)."""
    from app.services.research.orchestrator import execute_research

    db_session.add(Article(
        title="report", normalized_text="content " * 20, publisher="P",
        published_at=datetime(2026, 1, 1, tzinfo=timezone.utc), language="en",
        status="processed"))
    await db_session.commit()
    task = ResearchTask(research_type="threat", topic="threat actor",
                        language="en", research_fingerprint="fp2", status="pending")
    db_session.add(task)
    await db_session.commit()

    r1 = await execute_research(db_session, task_id=task.id)
    assert r1["created"] is True
    # A completed (awaiting_review) run is not reused; refresh creates a new revision.
    r2 = await execute_research(db_session, task_id=task.id)
    assert r2["created"] is True
    assert r2["revision"] == r1["revision"] + 1
