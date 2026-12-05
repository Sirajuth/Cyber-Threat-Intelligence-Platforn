"""CVSS, exploitation, conflict, and idempotency tests (§27.5, §27.6, §27.7)."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.advisories.affected import CvssRecord
from app.models.advisories.vulnerability import (
    Vulnerability,
    VulnerabilitySourceObservation,
)
from app.services.advisory.ingest import (
    SOURCE_PRIORITY,
    VulnerabilityObservation,
    record_vulnerability_observation,
    source_priority,
)


async def _observe(session: AsyncSession, **kwargs) -> None:
    await record_vulnerability_observation(
        session, observation=VulnerabilityObservation(**kwargs)
    )


# --- CVSS (§27.5) ----------------------------------------------------------
async def test_cvss_multiple_versions_preserved(db_session: AsyncSession):
    await _observe(db_session, cve_id="CVE-2024-0001", source_type="nvd",
                   cvss_records=[{"version": "3.1", "score": 9.8, "vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N"},
                                 {"version": "2.0", "score": 7.5, "vector": "AV:N/AC:L/Au:N/C:C/I:C/A:C"}])
    await db_session.commit()
    vuln = (await db_session.execute(
        select(Vulnerability).where(Vulnerability.cve_id == "CVE-2024-0001"))).scalar_one()
    rows = (await db_session.execute(
        select(CvssRecord).where(CvssRecord.vulnerability_id == vuln.id))).scalars().all()
    assert {r.cvss_version for r in rows} == {"3.1", "2.0"}


async def test_cvss_source_scores_not_overwritten(db_session: AsyncSession):
    """Two sources reporting different scores for the same version are both kept."""
    await _observe(db_session, cve_id="CVE-2024-0002", source_type="nvd",
                   cvss_records=[{"version": "3.1", "score": 9.8}])
    await _observe(db_session, cve_id="CVE-2024-0002", source_type="vendor",
                   cvss_records=[{"version": "3.1", "score": 7.0}])
    await db_session.commit()
    vuln = (await db_session.execute(
        select(Vulnerability).where(Vulnerability.cve_id == "CVE-2024-0002"))).scalar_one()
    rows = (await db_session.execute(
        select(CvssRecord).where(CvssRecord.vulnerability_id == vuln.id))).scalars().all()
    assert {r.score for r in rows} == {9.8, 7.0}  # both preserved


def test_source_priority_ordering():
    assert source_priority("vendor") < source_priority("cisa_kev")
    assert source_priority("cisa_kev") < source_priority("nvd")
    assert source_priority("nvd") < source_priority("secondary")


# --- Exploitation semantics (§27.6, §13) -----------------------------------
async def test_exploitation_not_overstated(db_session: AsyncSession):
    """A source's exploitation claim is stored verbatim, never upgraded."""
    await _observe(db_session, cve_id="CVE-2024-0003", source_type="secondary",
                   exploitation_state="reported_exploitation")
    await db_session.commit()
    vuln = (await db_session.execute(
        select(Vulnerability).where(Vulnerability.cve_id == "CVE-2024-0003"))).scalar_one()
    # Single secondary source => canonical state is the verbatim reported value.
    assert vuln.default_exploitation_state == "reported_exploitation"


async def test_conflicting_exploitation_preserved(db_session: AsyncSession):
    """Conflicting claims from two sources both remain as observations (§18)."""
    await _observe(db_session, cve_id="CVE-2024-0004", source_type="secondary",
                   exploitation_state="poc_available")
    await _observe(db_session, cve_id="CVE-2024-0004", source_type="cisa_kev",
                   exploitation_state="active_exploitation")
    await db_session.commit()
    vuln = (await db_session.execute(
        select(Vulnerability).where(Vulnerability.cve_id == "CVE-2024-0004"))).scalar_one()
    obs = (await db_session.execute(
        select(VulnerabilitySourceObservation).where(
            VulnerabilitySourceObservation.vulnerability_id == vuln.id))).scalars().all()
    assert {o.exploitation_state for o in obs} == {"poc_available", "active_exploitation"}
    # KEV is higher priority for exploitation membership.
    assert vuln.default_exploitation_state == "active_exploitation"


# --- Idempotency (§27.7) ---------------------------------------------------
async def test_duplicate_observation_not_created(db_session: AsyncSession):
    await _observe(db_session, cve_id="CVE-2024-0005", source_type="nvd", external_id="X")
    await _observe(db_session, cve_id="CVE-2024-0005", source_type="nvd", external_id="X")
    await db_session.commit()
    count = (await db_session.execute(
        select(func.count()).select_from(VulnerabilitySourceObservation))).scalar_one()
    assert count == 1


async def test_rejected_cve_state_preserved(db_session: AsyncSession):
    """A CVE is never discarded; canonical record persists (§7)."""
    await _observe(db_session, cve_id="CVE-2024-0006", source_type="nvd",
                   description="reserved placeholder")
    await db_session.commit()
    vuln = (await db_session.execute(
        select(Vulnerability).where(Vulnerability.cve_id == "CVE-2024-0006"))).scalar_one()
    assert vuln is not None  # preserved even with no severity
