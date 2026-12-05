"""Advisory candidate processing (Milestone 4 §16, §17, §21).

Turns an extracted advisory candidate into a canonical Advisory with a version,
source reference, and linked vulnerabilities. Creates advisory candidates with
review states when certainty is insufficient; never fabricates.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.advisories.advisory import (
    Advisory,
    AdvisorySourceReference,
    AdvisoryVersion,
)
from app.models.article import Article
from app.models.enums import AdvisoryStatus, ReviewState
from app.services.advisory.extraction import extract_advisory_candidate
from app.services.advisory.ingest import (
    VulnerabilityObservation,
    content_hash,
    record_vulnerability_observation,
)

logger = structlog.get_logger(__name__)


@dataclass
class CandidateResult:
    advisory_id: str
    created: bool
    linked_cves: list[str]


async def _get_or_create_advisory(
    session: AsyncSession,
    *,
    publisher: str,
    advisory_id: str,
    title: str,
) -> tuple[Advisory, bool]:
    existing = (await session.execute(
        select(Advisory).where(
            Advisory.publisher == publisher, Advisory.advisory_id == advisory_id
        )
    )).scalar_one_or_none()
    if existing is not None:
        return existing, False
    advisory = Advisory(
        publisher=publisher, advisory_id=advisory_id, title=title[:512],
        status=AdvisoryStatus.DRAFT, review_state=ReviewState.PENDING_REVIEW,
    )
    session.add(advisory)
    await session.flush()
    return advisory, True


async def process_advisory_candidate(
    session: AsyncSession,
    *,
    article: Article,
    publisher: str = "unknown",
) -> CandidateResult:
    """Extract and persist an advisory candidate from an article (§16, §17)."""
    text = article.normalized_text or article.content or ""
    candidate = extract_advisory_candidate(
        article_id=str(article.id), title=article.title or "", text=text,
    )

    if not candidate.cves and not candidate.suggested_advisory_id:
        raise ValueError("Article does not contain an advisory candidate")

    advisory_identifier = (
        candidate.suggested_advisory_id
        or (candidate.cves[0] if candidate.cves else f"ART-{article.id}")
    )

    advisory, created = await _get_or_create_advisory(
        session, publisher=publisher, advisory_id=advisory_identifier,
        title=article.title or advisory_identifier,
    )

    # Advisory version with content fingerprint (§8). Material content change
    # (new hash) produces a new version; identical content reuses the version.
    content = {
        "title": article.title,
        "text": (article.normalized_text or article.content or "")[:4000],
    }
    version_hash = content_hash(content)
    existing_version = (await session.execute(
        select(AdvisoryVersion).where(
            AdvisoryVersion.advisory_id == advisory.id,
            AdvisoryVersion.content_hash == version_hash,
        )
    )).scalar_one_or_none()
    if existing_version is None:
        version_count = (await session.execute(
            select(func.count()).select_from(AdvisoryVersion)
            .where(AdvisoryVersion.advisory_id == advisory.id)
        )).scalar_one()
        session.add(AdvisoryVersion(
            advisory_id=advisory.id, version=version_count + 1,
            title=article.title[:512], summary=(article.summary or None),
            description=(article.normalized_text or article.content or None),
            content_hash=version_hash,
        ))
        await session.flush()

    # Source reference to the originating article (§9).
    session.add(AdvisorySourceReference(
        advisory_id=advisory.id, source_type="article", article_id=article.id,
        retrieved_at=datetime.now(timezone.utc),
    ))

    # Link CVEs to canonical vulnerabilities (§24).
    linked_cves: list[str] = []
    for cve in candidate.cves:
        observation = VulnerabilityObservation(
            cve_id=cve, source_type="article", external_id=str(article.id),
            description=(article.summary or article.title),
            observed_at=datetime.now(timezone.utc),
        )
        vuln, _ = await record_vulnerability_observation(session, observation=observation)
        linked_cves.append(vuln.cve_id)
        advisory.canonical_vulnerability_id = vuln.id

    await session.flush()
    await session.commit()
    return CandidateResult(str(advisory.id), created, linked_cves)
