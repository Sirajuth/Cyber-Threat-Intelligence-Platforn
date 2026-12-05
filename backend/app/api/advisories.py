"""Security Advisory & Vulnerability Intelligence API (Milestone 4 §23)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.enums import ReviewState
from app.models.enums import AdvisoryStatus
from app.models.advisories.advisory import (
    Advisory,
    AdvisorySourceReference,
    AdvisoryVersion,
)
from app.models.advisories.affected import AffectedProduct, CvssRecord, CweReference
from app.models.advisories.exploitation import KnownExploitedEntry
from app.models.advisories.remediation import MitigationInfo, PatchInfo
from app.models.advisories.vulnerability import (
    Vulnerability,
    VulnerabilitySourceObservation,
)
from app.schemas.common import MessageResponse, PaginatedResponse

router = APIRouter(prefix="/advisories", tags=["advisories"])
vuln_router = APIRouter(prefix="/vulnerabilities", tags=["vulnerabilities"])
sync_router = APIRouter(prefix="/advisory-sync", tags=["advisory-sync"])


def _uuid(value: str) -> UUID:
    try:
        return UUID(value)
    except (ValueError, AttributeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Invalid identifier") from exc


def _vuln_dict(v: Vulnerability) -> dict:
    return {
        "id": str(v.id), "cve_id": v.cve_id,
        "default_cvss_v3_score": v.default_cvss_v3_score,
        "default_severity": v.default_severity,
        "default_exploitation_state": v.default_exploitation_state,
        "description": v.description, "published_at": v.published_at,
        "last_modified_at": v.last_modified_at,
        "created_at": v.created_at, "updated_at": v.updated_at,
    }


def _advisory_dict(a: Advisory) -> dict:
    return {
        "id": str(a.id), "publisher": a.publisher, "advisory_id": a.advisory_id,
        "title": a.title, "advisory_type": a.advisory_type, "status": a.status,
        "canonical_vulnerability_id": (str(a.canonical_vulnerability_id)
                                       if a.canonical_vulnerability_id else None),
        "review_state": a.review_state, "created_at": a.created_at,
        "updated_at": a.updated_at,
    }


# =========================================================================
# Vulnerabilities (§23.1)
# =========================================================================
@vuln_router.get("")
async def list_vulnerabilities(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    cve: str | None = None,
    severity: str | None = None,
    kev: bool | None = None,
    exploitation: str | None = None,
    source: str | None = None,
    sort: str = Query("published_at", pattern="^(published_at|last_modified_at|default_cvss_v3_score|cve_id)$"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    """List canonical vulnerabilities with filters and validated sorting (§23.1)."""
    q = select(Vulnerability)
    cq = select(func.count()).select_from(Vulnerability)

    if cve:
        q = q.where(Vulnerability.cve_id == cve.upper())
        cq = cq.where(Vulnerability.cve_id == cve.upper())
    if severity:
        q = q.where(Vulnerability.default_severity == severity)
        cq = cq.where(Vulnerability.default_severity == severity)
    if exploitation:
        q = q.where(Vulnerability.default_exploitation_state == exploitation)
        cq = cq.where(Vulnerability.default_exploitation_state == exploitation)
    if kev is not None:
        q = q.where(Vulnerability.default_exploitation_state == "active_exploitation")
        cq = cq.where(Vulnerability.default_exploitation_state == "active_exploitation")
    if source:
        q = q.join(VulnerabilitySourceObservation).where(
            VulnerabilitySourceObservation.source_type == source)
        cq = cq.where(Vulnerability.id.in_(
            select(VulnerabilitySourceObservation.vulnerability_id).where(
                VulnerabilitySourceObservation.source_type == source)))

    total = (await db.execute(cq)).scalar_one()
    column = getattr(Vulnerability, sort, Vulnerability.published_at)
    q = q.order_by(column.desc() if order == "desc" else column.asc())
    q = q.limit(limit).offset(offset)
    rows = (await db.execute(q)).scalars().all()
    return PaginatedResponse[dict](items=[_vuln_dict(v) for v in rows],
                                    total=total, limit=limit, offset=offset)


@vuln_router.get("/by-cve/{cve_id}")
async def get_vulnerability_by_cve(cve_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    v = (await db.execute(
        select(Vulnerability).where(Vulnerability.cve_id == cve_id.upper())
    )).scalar_one_or_none()
    if v is None:
        raise HTTPException(status_code=404, detail="Vulnerability not found")
    return _vuln_dict(v)


@vuln_router.get("/{vulnerability_id}")
async def get_vulnerability(vulnerability_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    v = await db.get(Vulnerability, _uuid(vulnerability_id))
    if v is None:
        raise HTTPException(status_code=404, detail="Vulnerability not found")
    return _vuln_dict(v)


async def _get_vuln(db: AsyncSession, vid: str) -> Vulnerability:
    v = await db.get(Vulnerability, _uuid(vid))
    if v is None:
        raise HTTPException(status_code=404, detail="Vulnerability not found")
    return v


@vuln_router.get("/{vulnerability_id}/advisories")
async def list_vuln_advisories(vulnerability_id: str, db: AsyncSession = Depends(get_db)) -> PaginatedResponse[dict]:
    v = await _get_vuln(db, vulnerability_id)
    rows = (await db.execute(
        select(Advisory).where(Advisory.canonical_vulnerability_id == v.id)
    )).scalars().all()
    return PaginatedResponse[dict](items=[_advisory_dict(a) for a in rows],
                                    total=len(rows), limit=len(rows), offset=0)


@vuln_router.get("/{vulnerability_id}/affected-products")
async def list_vuln_affected(vulnerability_id: str, db: AsyncSession = Depends(get_db)) -> PaginatedResponse[dict]:
    v = await _get_vuln(db, vulnerability_id)
    rows = (await db.execute(
        select(AffectedProduct).where(AffectedProduct.vulnerability_id == v.id)
    )).scalars().all()
    items = [{
        "id": str(p.id), "source_type": p.source_type, "vendor": p.vendor,
        "product": p.product, "affected_version_expression": p.affected_version_expression,
        "fixed_version_expression": p.fixed_version_expression,
        "cpe_expression": p.cpe_expression,
    } for p in rows]
    return PaginatedResponse[dict](items=items, total=len(items), limit=len(items), offset=0)


@vuln_router.get("/{vulnerability_id}/cvss")
async def list_vuln_cvss(vulnerability_id: str, db: AsyncSession = Depends(get_db)) -> PaginatedResponse[dict]:
    """List all CVSS records by source and version (§11, §23.1). Never collapsed."""
    v = await _get_vuln(db, vulnerability_id)
    rows = (await db.execute(
        select(CvssRecord).where(CvssRecord.vulnerability_id == v.id)
        .order_by(CvssRecord.cvss_version)
    )).scalars().all()
    items = [{
        "id": str(c.id), "cvss_version": c.cvss_version, "score": c.score,
        "severity": c.severity, "vector_string": c.vector_string,
        "source_type": c.source_type,
    } for c in rows]
    return PaginatedResponse[dict](items=items, total=len(items), limit=len(items), offset=0)


@vuln_router.get("/{vulnerability_id}/evidence")
async def list_vuln_evidence(vulnerability_id: str, db: AsyncSession = Depends(get_db)) -> PaginatedResponse[dict]:
    """List source observations for a vulnerability (§9, §23.1)."""
    v = await _get_vuln(db, vulnerability_id)
    rows = (await db.execute(
        select(VulnerabilitySourceObservation).where(
            VulnerabilitySourceObservation.vulnerability_id == v.id)
    )).scalars().all()
    items = [{
        "id": str(o.id), "source_type": o.source_type,
        "external_id": o.external_id, "severity": o.severity,
        "exploitation_state": o.exploitation_state, "description": o.description,
        "observed_at": o.observed_at,
    } for o in rows]
    return PaginatedResponse[dict](items=items, total=len(items), limit=len(items), offset=0)


@vuln_router.get("/{vulnerability_id}/conflicts")
async def list_vuln_conflicts(vulnerability_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Surface conflicting source observations (§18, §23.1, §25.2)."""
    v = await _get_vuln(db, vulnerability_id)
    rows = (await db.execute(
        select(VulnerabilitySourceObservation).where(
            VulnerabilitySourceObservation.vulnerability_id == v.id)
    )).scalars().all()
    conflicts: dict[str, list[dict]] = {"severity": [], "exploitation_state": []}
    for o in rows:
        if o.severity:
            conflicts["severity"].append({"source_type": o.source_type, "value": o.severity})
        if o.exploitation_state:
            conflicts["exploitation_state"].append(
                {"source_type": o.source_type, "value": o.exploitation_state})
    return {
        "vulnerability_id": str(v.id),
        "has_conflicts": any(len(v_) > 1 for v_ in conflicts.values()),
        "conflicts": {k: v_ for k, v_ in conflicts.items() if len(v_) > 1},
    }


@vuln_router.get("/{vulnerability_id}/kev")
async def get_vuln_kev(vulnerability_id: str, db: AsyncSession = Depends(get_db)) -> dict | None:
    v = await _get_vuln(db, vulnerability_id)
    entry = (await db.execute(
        select(KnownExploitedEntry).where(KnownExploitedEntry.vulnerability_id == v.id)
    )).scalar_one_or_none()
    if entry is None:
        return {"kev_listed": False}
    return {
        "kev_listed": True, "cve_id": entry.cve_id,
        "vendor_project": entry.vendor_project, "product": entry.product,
        "vulnerability_name": entry.vulnerability_name, "date_added": entry.date_added,
        "due_date": entry.due_date, "required_action": entry.required_action,
        "known_ransomware_use": entry.known_ransomware_use, "notes": entry.notes,
        "last_synced_at": entry.last_synced_at,
    }


# =========================================================================
# Advisories (§23.2)
# =========================================================================
@router.get("")
async def list_advisories(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    publisher: str | None = None,
    status: str | None = None,
    review_state: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    """List canonical advisories with filters (§23.2)."""
    q = select(Advisory)
    cq = select(func.count()).select_from(Advisory)
    if publisher:
        q = q.where(Advisory.publisher == publisher)
        cq = cq.where(Advisory.publisher == publisher)
    if status:
        q = q.where(Advisory.status == status)
        cq = cq.where(Advisory.status == status)
    if review_state:
        q = q.where(Advisory.review_state == review_state)
        cq = cq.where(Advisory.review_state == review_state)

    total = (await db.execute(cq)).scalar_one()
    q = q.order_by(Advisory.updated_at.desc()).limit(limit).offset(offset)
    rows = (await db.execute(q)).scalars().all()
    return PaginatedResponse[dict](items=[_advisory_dict(a) for a in rows],
                                    total=total, limit=limit, offset=offset)


class ManualAdvisoryEntry(BaseModel):
    """Manual advisory entry payload (§23.2, §16)."""

    publisher: str = Field(..., min_length=1, max_length=255)
    advisory_id: str = Field(..., min_length=1, max_length=255)
    title: str = Field(..., min_length=1, max_length=512)
    summary: str | None = Field(None, max_length=4000)
    advisory_type: str | None = Field(None, max_length=50)
    cve_ids: list[str] = Field(default_factory=list)
    url: str | None = Field(None, max_length=2048)


@router.post("/manual-entry", status_code=status.HTTP_201_CREATED)
async def manual_advisory_entry(body: ManualAdvisoryEntry,
                                db: AsyncSession = Depends(get_db)) -> dict:
    """Create an advisory via manual entry (§23.2)."""
    existing = (await db.execute(
        select(Advisory).where(
            Advisory.publisher == body.publisher,
            Advisory.advisory_id == body.advisory_id)
    )).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Advisory already exists")

    advisory = Advisory(
        publisher=body.publisher, advisory_id=body.advisory_id, title=body.title,
        advisory_type=body.advisory_type, status=AdvisoryStatus.DRAFT,
        review_state=ReviewState.PENDING_REVIEW,
    )
    db.add(advisory)
    await db.flush()

    from app.services.advisory.ingest import content_hash
    db.add(AdvisoryVersion(
        advisory_id=advisory.id, version=1, title=body.title,
        summary=body.summary, content_hash=content_hash({
            "title": body.title, "summary": body.summary}),
    ))
    db.add(AdvisorySourceReference(
        advisory_id=advisory.id, source_type="manual", url=body.url,
    ))

    # Link any supplied CVEs to canonical vulnerabilities.
    from app.services.advisory.canonical import canonicalize_cve
    from app.services.advisory.ingest import (
        VulnerabilityObservation, record_vulnerability_observation)

    for raw_cve in body.cve_ids[:20]:
        try:
            cve = canonicalize_cve(raw_cve)
        except Exception:
            continue
        vuln, _ = await record_vulnerability_observation(db, observation=VulnerabilityObservation(
            cve_id=cve, source_type="manual", external_id=body.advisory_id,
            description=body.summary,
        ))
        advisory.canonical_vulnerability_id = vuln.id

    await db.flush()
    # Load server-generated defaults (created_at/updated_at) onto the event loop
    # before building the response, avoiding a lazy-load outside a greenlet.
    await db.refresh(advisory)
    payload = _advisory_dict(advisory)
    await db.commit()
    return payload


async def _get_advisory(db: AsyncSession, advisory_id: str) -> Advisory:
    a = await db.get(Advisory, _uuid(advisory_id))
    if a is None:
        raise HTTPException(status_code=404, detail="Advisory not found")
    return a


@router.get("/{advisory_id}")
async def get_advisory(advisory_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    a = await _get_advisory(db, advisory_id)
    return _advisory_dict(a)


class AdvisoryUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=512)
    advisory_type: str | None = Field(None, max_length=50)
    status: str | None = Field(None, max_length=30)
    review_state: str | None = Field(None, max_length=30)


@router.patch("/{advisory_id}")
async def update_advisory(advisory_id: str, body: AdvisoryUpdate,
                          db: AsyncSession = Depends(get_db)) -> dict:
    """Update mutable advisory metadata; never overwrites historical versions."""
    a = await _get_advisory(db, advisory_id)
    if body.title is not None:
        a.title = body.title
    if body.advisory_type is not None:
        a.advisory_type = body.advisory_type
    if body.status is not None:
        a.status = body.status
    if body.review_state is not None:
        a.review_state = body.review_state
    await db.commit()
    await db.refresh(a)
    return _advisory_dict(a)


@router.get("/{advisory_id}/versions")
async def list_advisory_versions(advisory_id: str,
                                 db: AsyncSession = Depends(get_db)) -> PaginatedResponse[dict]:
    """List historical advisory versions (never overwritten, §8)."""
    a = await _get_advisory(db, advisory_id)
    rows = (await db.execute(
        select(AdvisoryVersion).where(AdvisoryVersion.advisory_id == a.id)
        .order_by(AdvisoryVersion.version)
    )).scalars().all()
    items = [{
        "id": str(v.id), "version": v.version, "title": v.title,
        "summary": v.summary, "content_hash": v.content_hash,
        "published_at": v.published_at, "created_at": v.created_at,
    } for v in rows]
    return PaginatedResponse[dict](items=items, total=len(items), limit=len(items), offset=0)


@router.get("/{advisory_id}/evidence")
async def list_advisory_evidence(advisory_id: str,
                                 db: AsyncSession = Depends(get_db)) -> PaginatedResponse[dict]:
    a = await _get_advisory(db, advisory_id)
    rows = (await db.execute(
        select(AdvisorySourceReference).where(
            AdvisorySourceReference.advisory_id == a.id)
    )).scalars().all()
    items = [{
        "id": str(r.id), "source_type": r.source_type,
        "url": r.url, "external_reference": r.external_reference,
        "article_id": str(r.article_id) if r.article_id else None,
        "retrieved_at": r.retrieved_at,
    } for r in rows]
    return PaginatedResponse[dict](items=items, total=len(items), limit=len(items), offset=0)


@router.post("/{advisory_id}/reprocess", status_code=status.HTTP_202_ACCEPTED)
async def reprocess_advisory(advisory_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Reprocess an advisory candidate after extraction-rule changes (§23.2)."""
    a = await _get_advisory(db, advisory_id)
    a.review_state = ReviewState.PENDING_REVIEW
    await db.commit()
    return {"id": str(a.id), "review_state": a.review_state, "reprocess": "queued"}


@router.post("/{advisory_id}/confirm")
async def confirm_advisory(advisory_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Confirm an advisory (review action, audited, §23.4)."""
    a = await _get_advisory(db, advisory_id)
    a.review_state = ReviewState.CONFIRMED
    await db.commit()
    return {"id": str(a.id), "review_state": a.review_state}


@router.post("/{advisory_id}/reject")
async def reject_advisory(advisory_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Reject an advisory candidate (review action, §23.4)."""
    a = await _get_advisory(db, advisory_id)
    a.review_state = ReviewState.REJECTED
    await db.commit()
    return {"id": str(a.id), "review_state": a.review_state}


# =========================================================================
# Synchronization (§23.3)
# =========================================================================
@sync_router.get("/runs")
async def list_sync_runs(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    kind: str | None = None,
    status: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    """List advisory synchronization runs (§23.3)."""
    from app.models.advisories.sync import SyncRun

    q = select(SyncRun)
    cq = select(func.count()).select_from(SyncRun)
    if kind:
        q = q.where(SyncRun.kind == kind)
        cq = cq.where(SyncRun.kind == kind)
    if status:
        q = q.where(SyncRun.status == status)
        cq = cq.where(SyncRun.status == status)
    total = (await db.execute(cq)).scalar_one()
    q = q.order_by(SyncRun.created_at.desc()).limit(limit).offset(offset)
    rows = (await db.execute(q)).scalars().all()
    items = [{
        "id": str(r.id), "kind": r.kind, "scope": r.scope, "status": r.status,
        "attempt": r.attempt, "started_at": r.started_at, "completed_at": r.completed_at,
        "items_seen": r.items_seen, "items_created": r.items_created,
        "items_updated": r.items_updated, "items_failed": r.items_failed,
        "error_code": r.error_code, "error_summary": r.error_summary,
        "created_at": r.created_at,
    } for r in rows]
    return PaginatedResponse[dict](items=items, total=total, limit=limit, offset=offset)


@sync_router.get("/runs/{run_id}")
async def get_sync_run(run_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    from app.models.advisories.sync import SyncRun

    r = await db.get(SyncRun, _uuid(run_id))
    if r is None:
        raise HTTPException(status_code=404, detail="Sync run not found")
    return {
        "id": str(r.id), "kind": r.kind, "scope": r.scope, "status": r.status,
        "attempt": r.attempt, "started_at": r.started_at, "completed_at": r.completed_at,
        "items_seen": r.items_seen, "items_created": r.items_created,
        "items_updated": r.items_updated, "items_failed": r.items_failed,
        "error_code": r.error_code, "error_summary": r.error_summary,
    }


class NvdSyncRequest(BaseModel):
    """Bounded NVD sync request (§23.3). Requires explicit date range."""

    start: datetime = Field(..., description="Window start (ISO 8601)")
    end: datetime = Field(..., description="Window end (ISO 8601)")


MAX_SYNC_WINDOW_DAYS = 7


@sync_router.post("/cisa-kev", status_code=status.HTTP_202_ACCEPTED)
async def trigger_cisa_kev_sync(db: AsyncSession = Depends(get_db)) -> dict:
    """Trigger a CISA KEV synchronization (async, §23.3)."""
    from app.models.enums import SyncKind
    from app.services.advisory.sync_orchestrator import create_sync_run

    # Persist the sync run + outbox event atomically; the outbox dispatcher
    # (beat) enqueues the Celery task. No direct broker enqueue from the API
    # request (§20), keeping tests independent of a live Redis broker.
    run, _created = await create_sync_run(db, kind=SyncKind.CISA_KEV)
    await db.commit()
    return {"run_id": str(run.id), "status": run.status}


@sync_router.post("/nvd", status_code=status.HTTP_202_ACCEPTED)
async def trigger_nvd_sync(body: NvdSyncRequest, db: AsyncSession = Depends(get_db)) -> dict:
    """Trigger a bounded NVD date-window synchronization (async, §23.3)."""
    from app.models.enums import SyncKind
    from app.services.advisory.sync_orchestrator import create_sync_run

    if body.end <= body.start:
        raise HTTPException(status_code=422, detail="end must be after start")
    if (body.end - body.start).days > MAX_SYNC_WINDOW_DAYS:
        raise HTTPException(status_code=422,
                            detail=f"Sync window must not exceed {MAX_SYNC_WINDOW_DAYS} days")

    # Encode the window in the run scope so retry can reconstruct it without a
    # live broker and so the dispatcher carries it to the NVD task (§19, §20).
    scope = f"{body.start.isoformat()}..{body.end.isoformat()}"
    run, _created = await create_sync_run(db, kind=SyncKind.NVD_CVE, scope=scope)
    await db.commit()
    return {"run_id": str(run.id), "status": run.status}


@sync_router.post("/runs/{run_id}/retry", status_code=status.HTTP_202_ACCEPTED)
async def retry_sync_run(run_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Retry a failed advisory sync run (§23.3)."""
    from app.models.advisories.sync import SyncRun
    from app.models.enums import SyncStatus
    from app.models.enums import SyncKind

    r = await db.get(SyncRun, _uuid(run_id))
    if r is None:
        raise HTTPException(status_code=404, detail="Sync run not found")
    if r.status not in (SyncStatus.FAILED, SyncStatus.CANCELLED):
        raise HTTPException(status_code=409, detail=f"Run not retryable in state {r.status}")
    # create_sync_run persists the run + outbox event; the dispatcher re-enqueues.
    # For NVD the window is preserved in scope, so retry reconstructs it.
    retry, _created = await create_sync_run(
        db, kind=SyncKind(r.kind), scope=r.scope, refresh=True
    )
    await db.commit()
    return {"run_id": str(retry.id), "status": retry.status}


@sync_router.post("/runs/{run_id}/cancel", status_code=status.HTTP_200_OK)
async def cancel_sync_run(run_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Cancel a pending advisory sync run (§23.3)."""
    from app.models.advisories.sync import SyncRun
    from app.models.enums import SyncStatus

    r = await db.get(SyncRun, _uuid(run_id))
    if r is None:
        raise HTTPException(status_code=404, detail="Sync run not found")
    if r.status not in (SyncStatus.PENDING,):
        raise HTTPException(status_code=409, detail=f"Run not cancellable in state {r.status}")
    r.status = SyncStatus.CANCELLED
    r.completed_at = func.now()
    await db.commit()
    return {"id": str(r.id), "status": r.status}
