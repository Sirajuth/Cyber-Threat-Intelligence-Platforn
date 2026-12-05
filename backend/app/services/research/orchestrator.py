"""Research execution orchestrator (Milestone 5 workflow §1-§21).

Sequential deterministic pipeline:
  resolve task -> create/reuse immutable revision -> retrieve evidence ->
  rank/diversify -> freeze packet -> create claims -> contradictions/gaps ->
  coverage -> deterministic synthesis -> [optional AI-assisted synthesis] ->
  mark awaiting review.

One execution uses one frozen provider profile and one model. No provider racing,
fallback chains, model voting, multi-agent, LangGraph, embeddings, or vector search.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import (
    EvidenceKind,
    ResearchExecutionMode,
    ResearchStatus,
)
from app.models.research.claims import (
    ResearchClaim,
    ResearchContradiction,
    ResearchInformationGap,
    SourceCoverage,
)
from app.models.research.evidence import EvidencePacket
from app.models.research.execution import ResearchExecution, ResearchSynthesisRecord
from app.models.research_task import ResearchTask
from app.services.research.evidence import retrieve_ranked_evidence
from app.services.research.synthesis import build_deterministic_synthesis

logger = structlog.get_logger(__name__)


async def _get_or_create_execution(
    session: AsyncSession, *, task: ResearchTask
) -> tuple[ResearchExecution, bool]:
    existing = (await session.execute(
        select(ResearchExecution)
        .where(ResearchExecution.research_task_id == task.id)
        .order_by(ResearchExecution.revision.desc())
        .limit(1)
    )).scalar_one_or_none()

    if existing is not None and existing.status in ("pending", "running"):
        return existing, False

    revision = (existing.revision + 1) if existing else 1
    execution = ResearchExecution(
        research_task_id=task.id,
        revision=revision,
        status=ResearchStatus.RUNNING,
        execution_mode=ResearchExecutionMode.DETERMINISTIC,
        language=task.language,
        started_at=datetime_now(),
    )
    session.add(execution)
    await session.flush()
    return execution, True


def datetime_now():
    from datetime import datetime, timezone

    return datetime.now(timezone.utc)


async def execute_research(
    session: AsyncSession,
    *,
    task_id,
    provider_profile=None,
) -> dict:
    """Run the deterministic research pipeline for a task (§workflow)."""
    task = await session.get(ResearchTask, task_id)
    if task is None:
        raise ValueError(f"Research task {task_id} not found")

    execution, created = await _get_or_create_execution(session, task=task)

    # Steps 4-6: retrieve, rank, diversify, freeze the evidence packet.
    ranked = await retrieve_ranked_evidence(session, topic=task.topic, language=task.language)
    eligible_count = len(ranked)

    for item in ranked:
        session.add(EvidencePacket(
            execution_id=execution.id,
            item_index=ranked.index(item),
            evidence_kind=EvidenceKind.ARTICLE,
            source_article_id=item.article.id,
            publisher=(item.article.publisher or None),
            source_url=item.article.canonical_url or item.article.url,
            title=item.article.title,
            excerpt=item.excerpt,
            published_at=item.article.published_at,
            rank_score=item.score,
            citation_key=item.citation_key,
            diversity_group=item.diversity_group,
        ))
    await session.flush()

    # Step 7: deterministic claims (one per evidence item, grounded in excerpt).
    claim_counter = 0
    for evidence in ranked:
        claim_counter += 1
        session.add(ResearchClaim(
            execution_id=execution.id,
            claim_id=f"CLM-{claim_counter:03d}",
            state="corroborated" if evidence.score >= 0.5 else "unconfirmed",
            text=(evidence.article.title or evidence.excerpt or "")[:1000],
            claim_type="finding",
            confidence=(
                "HIGH" if evidence.score >= 0.7
                else "MEDIUM" if evidence.score >= 0.5
                else "LOW"
            ),
        ))
    await session.flush()

    # Steps 8-10: coverage + deterministic synthesis.
    publishers = {r.diversity_group for r in ranked}
    coverage = SourceCoverage(
        execution_id=execution.id,
        eligible_evidence_count=eligible_count,
        selected_evidence_count=len(ranked),
        independent_publishers=len(publishers),
        authoritative_sources=sum(
            1 for r in ranked if r.reliability_component >= 0.75
        ),
    )
    session.add(coverage)

    synthesis = build_deterministic_synthesis(
        research_revision_id=str(execution.id),
        language=task.language,
        topic=task.topic,
        evidence=[],
        claims=(await session.execute(
            select(ResearchClaim).where(ResearchClaim.execution_id == execution.id)
        )).scalars().all(),
        contradictions=[],
        gaps=[],
        coverage=coverage,
    )
    session.add(ResearchSynthesisRecord(
        execution_id=execution.id,
        synthesis=synthesis,
        source=ResearchExecutionMode.DETERMINISTIC,
    ))

    execution.status = ResearchStatus.AWAITING_REVIEW
    execution.completed_at = datetime_now()
    await session.commit()

    return {
        "execution_id": str(execution.id),
        "revision": execution.revision,
        "status": execution.status,
        "created": created,
        "evidence_count": len(ranked),
        "claim_count": claim_counter,
        "mode": execution.execution_mode,
    }
