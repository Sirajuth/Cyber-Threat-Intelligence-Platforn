"""Collection run executor: fetch -> parse -> ingest (§12/§13/§10).

Runs inside the Celery worker. Claims the run, performs safe HTTP fetches,
parses RSS/Atom/HTML, ingests items with dedup + provenance, records attempts,
and updates run/source state transactionally. Partial failures preserve
successfully stored items (§16).
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.enums import AttemptStatus, CollectionStatus, CollectionTrigger, SourceType
from app.models.source import Source
from app.security.url_validator import URLValidationError, validate_external_url
from app.services.collection import runner
from app.services.collection.ingest import IncomingItem, ingest_item
from app.services.feed_parser import parse_feed
from app.services.html_extractor import extract_article
from app.services.http_client import (
    CollectionFetchError,
    SafeHTTPClient,
)

logger = structlog.get_logger(__name__)


async def execute_run(
    run_id: str,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
) -> dict[str, object]:
    """Execute a collection run end-to-end."""
    if session_factory is None:
        from app.db.session import get_session_factory

        session_factory = get_session_factory()

    run_uuid = UUID(run_id) if isinstance(run_id, str) else run_id
    async with session_factory() as session:
        run = await runner.claim_run(session, run_id=run_uuid)
        if run is None:
            return {"run_id": run_id, "status": "skipped", "reason": "not_claimable"}

        source = await session.get(Source, run.source_id)
        if source is None or source.status == "disabled":
            await runner.fail_run(session, run=run, error_code="SOURCE_DISABLED",
                                  error_summary="Source is disabled or missing.")
            await session.commit()
            return {"run_id": run_id, "status": "failed", "reason": "source_unavailable"}

        discovered = created = updated = exact_dups = failed_items = 0
        run_error: tuple[str, str] | None = None

        target_url = _target_url(source)
        fetch_client = SafeHTTPClient()
        attempt_number = 1
        attempt = await runner.start_attempt(session, run=run, attempt_number=attempt_number,
                                             requested_url=target_url)

        try:
            if source.source_type == SourceType.MANUAL:
                await runner.finish_attempt_failure(
                    session, attempt=attempt, error_code="NOT_SUPPORTED",
                    error_message="Manual sources are populated via manual entry.",
                    retryable=False,
                )
                await runner.complete_run(session, run=run, discovered=0, created=0,
                                          updated=0, exact_duplicates=0, failed=0)
                await session.commit()
                return {"run_id": run_id, "status": "completed", "created": 0}

            if not target_url:
                await runner.finish_attempt_failure(
                    session, attempt=attempt, error_code="NO_TARGET_URL",
                    error_message="Source has no feed/base URL configured.", retryable=False,
                )
                await runner.fail_run(session, run=run, error_code="NO_TARGET_URL",
                                      error_summary="No URL configured for source.")
                await runner.update_source_after_run(session, source=source, success=False,
                                                     error_code="NO_TARGET_URL")
                await session.commit()
                return {"run_id": run_id, "status": "failed"}

            fetch = await fetch_client.fetch(
                target_url, max_size=source.max_response_size_bytes
            )
            await runner.finish_attempt_success(
                session, attempt=attempt, final_url=fetch.final_url,
                http_status=fetch.status, content_type=fetch.content_type,
                size_bytes=fetch.size_bytes, duration_ms=fetch.duration_ms,
                redirect_count=fetch.redirect_count,
            )

            if fetch.not_modified:
                # HTTP 304: nothing new.
                await runner.complete_run(session, run=run, discovered=0, created=0,
                                          updated=0, exact_duplicates=0, failed=0)
                await runner.update_source_after_run(session, source=source, success=True)
                await session.commit()
                return {"run_id": run_id, "status": "completed", "not_modified": True}

            items = _parse_items(source.source_type, fetch.content, fetch.final_url)
            discovered = len(items)

            for item in items:
                try:
                    outcome = await ingest_item(
                        session, item=item, source_id=source.id,
                        collection_job_id=run.id,
                    )
                    if outcome.action == "created":
                        created += 1
                    elif outcome.action == "observation_updated":
                        updated += 1
                    else:
                        exact_dups += 1
                except Exception as exc:  # noqa: BLE001 - one bad item doesn't fail run
                    logger.warning("item_ingest_failed", error=str(exc))
                    failed_items += 1

            await runner.complete_run(session, run=run, discovered=discovered,
                                      created=created, updated=updated,
                                      exact_duplicates=exact_dups, failed=failed_items)
            await runner.update_source_after_run(session, source=source, success=True)
            await session.commit()
            return {
                "run_id": run_id, "status": "completed", "discovered": discovered,
                "created": created, "updated": updated, "duplicates": exact_dups,
                "failed": failed_items,
            }

        except CollectionFetchError as exc:
            await runner.finish_attempt_failure(
                session, attempt=attempt, error_code=exc.error_code,
                error_message=str(exc), retryable=exc.retryable,
            )
            run_error = (exc.error_code, str(exc))
            await runner.fail_run(session, run=run, error_code=exc.error_code,
                                  error_summary=str(exc))
            await runner.update_source_after_run(session, source=source, success=False,
                                                 error_code=exc.error_code)
            await session.commit()
            return {"run_id": run_id, "status": "failed", "error_code": exc.error_code}
        except URLValidationError as exc:
            await runner.finish_attempt_failure(
                session, attempt=attempt, error_code="SSRF_BLOCKED",
                error_message=str(exc), retryable=False,
            )
            await runner.fail_run(session, run=run, error_code="SSRF_BLOCKED",
                                  error_summary=str(exc))
            await runner.update_source_after_run(session, source=source, success=False,
                                                 error_code="SSRF_BLOCKED")
            await session.commit()
            return {"run_id": run_id, "status": "failed", "error_code": "SSRF_BLOCKED"}
        finally:
            await fetch_client.aclose()


def _target_url(source: Source) -> str | None:
    if source.source_type in (SourceType.RSS, SourceType.ATOM):
        return source.feed_url or source.base_url
    return source.base_url or source.feed_url


def _parse_items(source_type: str, content: bytes, fetched_url: str | None) -> list[IncomingItem]:
    """Parse fetched content into candidate items based on source type."""
    if source_type in (SourceType.RSS, SourceType.ATOM):
        result = parse_feed(content)
        return [
            IncomingItem(
                url=e.url,
                title=e.title,
                guid=e.guid,
                author=e.author,
                published_at=e.published_at,
                summary=e.summary,
                text=e.content or e.summary,
                feed_entry_id=e.guid,
            )
            for e in result.entries
        ]
    # Website: extract a single article page.
    html_text = content.decode("utf-8", errors="replace")
    extracted = extract_article(html_text)
    return [
        IncomingItem(
            url=fetched_url,
            title=extracted.title,
            author=extracted.author,
            published_at=_parse_iso(extracted.published_at),
            summary=extracted.description,
            text=extracted.text,
            canonical_url=extracted.canonical_url,
            publisher=extracted.publisher,
        )
    ]


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None
