"""Report generation orchestrator (§10 idempotency, §4 atomic write + validation).

Identity = report_generation_identity() over task/research revision/report
type/language/template+version/renderer version/document revision/config
snapshot/regeneration counter. Pending/processing requests return the existing
document; completed requests return the existing document unless refresh;
failed requests can be retried; explicit regeneration creates a new revision.

The API creates/claims the report and persists an outbox event atomically; the
outbox dispatcher (beat) enqueues the Celery task. The API never calls
apply_async directly, keeping tests independent of a live broker (matching the
Milestone 4 advisory-sync convention).
"""

from __future__ import annotations

import hashlib
import io
import uuid
from pathlib import Path
from dataclasses import dataclass
from datetime import datetime, timezone

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import (
    ApprovalStatus,
    DocumentValidation,
    ReportStatus,
)
from app.models.outbox_event import OutboxEvent
from app.models.report import Report
from app.models.report_document_revision import ReportDocumentRevision
from app.models.report_template import ReportTemplate
from app.models.report_template_version import ReportTemplateVersion
from app.models.research.execution import ResearchExecution, ResearchSynthesisRecord
from app.models.research.evidence import EvidencePacket
from app.models.research_task import ResearchTask
from app.services.file_storage import FileStorage, StorageError
from app.services.fingerprint import report_generation_identity
from app.services.reports import labels as L
from app.services.reports.template_schema import validate_template_config
from app.services.reports.content import (
    DocumentContext,
    build_document_context,
    input_snapshot_fingerprint,
)
from app.services.reports.renderer import (
    RENDERER_VERSION,
    estimate_page_count,
    render_report_docx,
    validate_docx,
)

logger = structlog.get_logger(__name__)

MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
DOCX_EXTENSION = ".docx"


@dataclass
class GenerationRequest:
    """A canonical report generation request."""

    research_task_id: str | None
    template_id: str
    report_type: str
    title: str | None
    language: str
    refresh: bool = False
    classification_marking: str | None = None
    handling_instructions: str | None = None
    reporting_period_start: datetime | None = None
    reporting_period_end: datetime | None = None
    requester: str | None = None


def human_document_id(report_id: uuid.UUID, revision: int) -> str:
    """Short, human-readable document identifier (§9)."""
    return f"CTIR-{str(report_id)[:8].upper()}-{revision:03d}"


async def _latest_completed_research(
    session: AsyncSession, task_id: uuid.UUID
) -> tuple[ResearchExecution, ResearchSynthesisRecord] | None:
    """Return the latest awaiting_review/completed execution with a synthesis."""
    execution = (await session.execute(
        select(ResearchExecution)
        .where(
            ResearchExecution.research_task_id == task_id,
            ResearchExecution.status.in_(["awaiting_review", "completed"]),
        )
        .order_by(ResearchExecution.revision.desc())
        .limit(1)
    )).scalar_one_or_none()
    if execution is None:
        return None
    record = (await session.execute(
        select(ResearchSynthesisRecord)
        .where(ResearchSynthesisRecord.execution_id == execution.id)
    )).scalar_one_or_none()
    if record is None:
        return None
    return execution, record


async def _evidence_for_execution(
    session: AsyncSession, execution_id: uuid.UUID
) -> list[dict]:
    """Return the frozen evidence packet for an execution as plain dicts."""
    rows = (await session.execute(
        select(EvidencePacket)
        .where(EvidencePacket.execution_id == execution_id)
        .order_by(EvidencePacket.item_index)
    )).scalars().all()
    return [{
        "citation_key": e.citation_key,
        "title": e.title,
        "publisher": e.publisher,
        "source_url": e.source_url,
        "published_at": e.published_at,
        "reliability_tier": e.reliability_tier,
    } for e in rows]


def _provider_metadata(execution: ResearchExecution) -> dict | None:
    """Frozen provider/model metadata, without credentials (§3)."""
    if execution.provider_profile_id is None:
        return None
    return {
        "provider_profile_id": str(execution.provider_profile_id),
        "execution_mode": execution.execution_mode,
        "prompt_template_version": execution.prompt_template_version,
    }


async def _get_or_create_template_version(
    session: AsyncSession, template: ReportTemplate
) -> ReportTemplateVersion:
    """Return the current immutable version snapshot, creating it if absent.

    Ensures every template has an immutable version snapshot so documents remain
    reproducible even if the mutable template row is later edited (§4, §9).
    """
    existing = (await session.execute(
        select(ReportTemplateVersion)
        .where(ReportTemplateVersion.template_id == template.id,
               ReportTemplateVersion.version == template.version)
    )).scalar_one_or_none()
    if existing is not None:
        return existing
    errors = validate_template_config(template.sections, template.formatting)
    if errors:
        # Fail closed: refuse to snapshot/activate an unsafe template config (§12).
        raise ValueError("Invalid template configuration: " + "; ".join(errors[:5]))
    version = ReportTemplateVersion(
        template_id=template.id,
        version=template.version,
        name=template.name,
        sections=template.sections,
        formatting=template.formatting,
        approval_workflow=template.approval_workflow,
        description=template.description,
        template_state="active",
        change_summary="Initial version snapshot.",
    )
    session.add(version)
    await session.flush()
    return version


async def _find_existing_report(
    session: AsyncSession, generation_identity: str
) -> Report | None:
    return (await session.execute(
        select(Report).where(Report.generation_identity == generation_identity)
    )).scalar_one_or_none()


async def request_report_generation(
    session: AsyncSession, request: GenerationRequest
) -> dict:
    """Create or reuse a report generation request and emit its outbox event (§10).

    Returns a dict describing the report and whether it was created. The outbox
    event is committed with the caller's transaction.
    """
    template = await session.get(ReportTemplate, uuid.UUID(request.template_id))
    if template is None:
        raise ValueError(f"Template {request.template_id} not found")

    language = L.normalize_language(request.language)
    template_version_row = await _get_or_create_template_version(session, template)

    # Resolve the eligible research revision (§3: from approved/eligible research).
    research_revision_id: str | None = None
    synthesis: dict = {}
    evidence: list[dict] = []
    provider_metadata: dict | None = None
    title = request.title

    if request.research_task_id:
        task_id = uuid.UUID(request.research_task_id)
        research = await _latest_completed_research(session, task_id)
        if research is not None:
            execution, record = research
            research_revision_id = str(execution.id)
            synthesis = record.synthesis or {}
            evidence = await _evidence_for_execution(session, execution.id)
            provider_metadata = _provider_metadata(execution)
            if not title:
                topic = (await session.get(ResearchTask, task_id))
                title = (topic.topic if topic else None) or template.name

    if not title:
        title = template.name

    # Config snapshot: the deterministic inputs that affect content.
    config_snapshot = {
        "report_type": request.report_type,
        "sections": template_version_row.sections,
        "formatting": template_version_row.formatting or {},
    }

    # The report's document_revision: reuse existing report row if any.
    document_revision = 1
    regeneration_counter = 0

    generation_identity = report_generation_identity(
        research_task_id=request.research_task_id,
        research_revision_id=research_revision_id,
        report_type=request.report_type,
        language=language,
        template_id=request.template_id,
        template_version=template.version,
        renderer_version=RENDERER_VERSION,
        document_revision=document_revision,
        config_snapshot=config_snapshot,
        regeneration_counter=regeneration_counter,
    )

    existing = await _find_existing_report(session, generation_identity)
    if existing is not None and not request.refresh:
        if existing.status in (ReportStatus.PENDING, ReportStatus.PROCESSING):
            return {"report_id": str(existing.id), "status": existing.status,
                    "created": False, "reused": True,
                    "generation_identity": generation_identity}
        if existing.status == ReportStatus.COMPLETED:
            return {"report_id": str(existing.id), "status": existing.status,
                    "created": False, "reused": True,
                    "generation_identity": generation_identity}
        # FAILED: retryable -> reset to pending and re-emit outbox.
        existing.status = ReportStatus.PENDING
        existing.error_message = None
        await session.flush()
        await _emit_outbox(session, existing, generation_identity)
        return {"report_id": str(existing.id), "status": existing.status,
                "created": True, "reused": False,
                "generation_identity": generation_identity}

    if existing is not None and request.refresh:
        # Explicit refresh: new document revision -> new identity.
        document_revision = existing.document_revision + 1
        regeneration_counter = document_revision
        generation_identity = report_generation_identity(
            research_task_id=request.research_task_id,
            research_revision_id=research_revision_id,
            report_type=request.report_type,
            language=language,
            template_id=request.template_id,
            template_version=template.version,
            renderer_version=RENDERER_VERSION,
            document_revision=document_revision,
            config_snapshot=config_snapshot,
            regeneration_counter=regeneration_counter,
        )
        existing = await _find_existing_report(session, generation_identity)
        if existing is not None:
            return {"report_id": str(existing.id), "status": existing.status,
                    "created": False, "reused": True,
                    "generation_identity": generation_identity}

    classification = (request.classification_marking
                      or L.default_classification(language))
    handling = (request.handling_instructions
                or L.default_handling(language))

    report = Report(
        research_task_id=(uuid.UUID(request.research_task_id)
                          if request.research_task_id else None),
        template_id=template.id,
        template_version_id=template_version_row.id,
        template_version=template.version,
        report_type=request.report_type,
        title=title,
        language=language,
        approval_status=_default_approval_status(request.report_type, template),
        generation_fingerprint=generation_identity,
        generation_identity=generation_identity,
        human_document_id=None,
        classification_marking=classification,
        handling_instructions=handling,
        publication_state="unpublished",
        reporting_period_start=request.reporting_period_start,
        reporting_period_end=request.reporting_period_end,
        status=ReportStatus.PENDING,
    )
    session.add(report)
    await session.flush()

    report.human_document_id = human_document_id(report.id, document_revision)
    report.document_revision = document_revision

    # Persist the outbox event atomically with the report (§10).
    await _emit_outbox(session, report, generation_identity)
    await session.flush()

    return {"report_id": str(report.id), "status": report.status,
            "created": True, "reused": False,
            "generation_identity": generation_identity,
            "document_revision": document_revision,
            "human_document_id": report.human_document_id}


def _default_approval_status(report_type: str, template: ReportTemplate) -> str:
    """Approval state for a new report, honouring the template workflow (§5)."""
    if template.approval_workflow == "automatic":
        return ApprovalStatus.NOT_REQUIRED
    return ApprovalStatus.PENDING_REVIEW


async def _emit_outbox(
    session: AsyncSession, report: Report, generation_identity: str
) -> None:
    """Persist the outbox event for a report generation (§10).

    The idempotency key is **attempt-aware**: a first request uses the bare
    generation identity, and each retry appends an attempt suffix. This keeps
    duplicate dispatch of a single attempt deduplicated (the DB unique partial
    index on idempotency_key) while allowing a failed generation to be retried
    without colliding with the original event (§10 "a failed generation can be
    retried safely"). The suffix is derived from the number of events already
    recorded for this report within the current transaction, so it is
    deterministic and race-free.
    """
    attempt = (await _outbox_event_count(session, report.id)) + 1
    key = f"report-generate-outbox:{generation_identity}"
    if attempt > 1:
        key = f"{key}:attempt-{attempt}"
    session.add(OutboxEvent(
        event_type="report.generate",
        aggregate_id=report.id,
        aggregate_type="report",
        payload={"report_id": str(report.id),
                 "generation_identity": generation_identity,
                 "attempt": attempt},
        idempotency_key=key,
    ))


async def _outbox_event_count(session: AsyncSession, report_id) -> int:
    """Count existing report.generate events for a report (for attempt suffix)."""
    result = await session.execute(
        select(func.count()).select_from(OutboxEvent).where(
            OutboxEvent.aggregate_id == report_id,
            OutboxEvent.event_type == "report.generate",
        )
    )
    return int(result.scalar_one() or 0)


# ---------------------------------------------------------------------------
# Worker-side rendering
# ---------------------------------------------------------------------------

def _relative_storage_path(report: Report, document_revision: int) -> str:
    return f"reports/{report.report_type}/{report.id}/revision-{document_revision}.docx"


async def render_report(session: AsyncSession, *, report_id: str) -> dict:
    """Render a report's DOCX from validated research data (§4).

    Idempotent: completed revisions are returned unchanged; a pending/failed
    revision is (re)rendered. Writes to a temp path, validates, atomically moves
    into the storage root, then records the immutable document revision.
    """
    report = await session.get(Report, uuid.UUID(report_id))
    if report is None:
        raise ValueError(f"Report {report_id} not found")

    generation_identity = report.generation_identity or report.generation_fingerprint

    existing_revision = (await session.execute(
        select(ReportDocumentRevision)
        .where(ReportDocumentRevision.generation_identity == generation_identity)
    )).scalar_one_or_none()
    if existing_revision is not None and existing_revision.status == "completed":
        return {"report_id": report_id,
                "document_revision_id": str(existing_revision.id),
                "status": "completed", "reused": True}

    document_revision = report.document_revision or 1

    # Claim the report for processing.
    report.status = ReportStatus.PROCESSING
    await session.commit()

    revision = existing_revision or ReportDocumentRevision(
        report_id=report.id,
        revision=document_revision,
        generation_identity=generation_identity,
        research_revision_id=None,
        template_id=report.template_id,
        template_version=report.template_version,
        renderer_version=RENDERER_VERSION,
        report_type=report.report_type,
        language=report.language,
        document_revision=document_revision,
        input_snapshot_fingerprint="pending",
        status="processing",
        validation=DocumentValidation.PENDING,
    )
    if existing_revision is None:
        session.add(revision)
        await session.flush()

    try:
        context, formatting = await _build_context(
            session, report, revision, document_revision
        )
        docx_bytes, _renderer_version = render_report_docx(
            context, formatting=formatting
        )

        validation = validate_docx(docx_bytes)
        page_estimate = estimate_page_count(docx_bytes)

        storage = FileStorage()
        relative_path = _relative_storage_path(report, document_revision)
        file_name = Path(relative_path).name
        storage.write_atomic(relative_path, docx_bytes)

        revision.research_revision_id = (
            uuid.UUID(context.provider_metadata["research_revision_id"])
            if context.provider_metadata
            and context.provider_metadata.get("research_revision_id") else None
        )
        revision.input_snapshot_fingerprint = context.metadata.get(
            "input_snapshot_fingerprint", ""
        )
        revision.output_checksum = validation.get("checksum")
        revision.storage_path = relative_path
        revision.file_name = file_name
        revision.mime_type = MIME_DOCX
        revision.file_size = validation.get("file_size")
        revision.page_count_estimate = page_estimate
        revision.validation = (
            DocumentValidation.VALID if validation.get("valid")
            else DocumentValidation.INVALID
        )
        revision.validation_detail = validation
        revision.provider_metadata = context.provider_metadata
        revision.generated_at = datetime.now(timezone.utc)
        revision.status = "completed" if validation.get("valid") else "invalid"

        report.status = (
            ReportStatus.COMPLETED if validation.get("valid")
            else ReportStatus.FAILED
        )
        report.file_path = relative_path
        report.file_size = validation.get("file_size")
        report.file_hash = validation.get("checksum")

        await session.commit()
        logger.info("report_rendered", report_id=report_id,
                    revision=document_revision, valid=validation.get("valid"),
                    size=validation.get("file_size"))
        return {"report_id": report_id,
                "document_revision_id": str(revision.id),
                "status": revision.status, "reused": False,
                "validation": validation}

    except Exception as exc:  # noqa: BLE001
        await session.rollback()
        report = await session.get(Report, uuid.UUID(report_id))
        if report is not None:
            report.status = ReportStatus.FAILED
            report.error_message = str(exc)[:2000]
        revision_row = (await session.execute(
            select(ReportDocumentRevision)
            .where(ReportDocumentRevision.generation_identity == generation_identity)
        )).scalar_one_or_none()
        if revision_row is not None:
            revision_row.status = "failed"
            revision_row.error_code = "RENDER_ERROR"
            revision_row.error_summary = str(exc)[:2000]
        await session.commit()
        logger.error("report_render_failed", report_id=report_id, error=str(exc))
        raise


async def _build_context(
    session: AsyncSession,
    report: Report,
    revision: ReportDocumentRevision,
    document_revision: int,
) -> tuple[DocumentContext, dict]:
    """Build the document context from the report's research revision (§4, §3)."""
    synthesis: dict = {}
    evidence: list[dict] = []
    provider_metadata: dict | None = None
    research_revision_id: str | None = None

    if report.research_task_id is not None:
        research = await _latest_completed_research(session, report.research_task_id)
        if research is not None:
            execution, record = research
            research_revision_id = str(execution.id)
            synthesis = record.synthesis or {}
            evidence = await _evidence_for_execution(session, execution.id)
            provider_metadata = _provider_metadata(execution)
            if provider_metadata is not None:
                provider_metadata["research_revision_id"] = research_revision_id

    template = await session.get(ReportTemplate, report.template_id)
    sections = template.sections if template else []
    formatting = template.formatting if template else {}

    metadata = {
        "input_snapshot_fingerprint": input_snapshot_fingerprint(
            synthesis, evidence, {"sections": sections, "formatting": formatting or {}}
        ),
    }

    report_type_name = L.report_type_name(report.report_type, report.language)

    return build_document_context(
        title=report.title,
        report_type=report.report_type,
        report_type_name=report_type_name,
        language=report.language,
        sections=sections,
        synthesis=synthesis,
        evidence=evidence,
        classification_marking=(
            report.classification_marking
            or L.default_classification(report.language)
        ),
        handling_instructions=(
            report.handling_instructions
            or L.default_handling(report.language)
        ),
        document_revision=document_revision,
        provider_metadata=provider_metadata,
        reporting_period_start=report.reporting_period_start,
        reporting_period_end=report.reporting_period_end,
        publication_date=report.publication_date,
        metadata=metadata,
    ), (formatting or {})
