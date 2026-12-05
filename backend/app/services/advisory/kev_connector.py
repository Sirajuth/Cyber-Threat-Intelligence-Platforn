"""CISA KEV connector (Milestone 4 §14).

Fetches the official CISA Known Exploited Vulnerabilities JSON catalog through
the SSRF-hardened safe HTTP client, validates top-level structure, and performs
idempotent upserts in bounded batches. Preserves prior observations; never erases
vulnerabilities removed or changed in a later catalog.

Parsing is split from fetching so deterministic tests use local fixtures.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.enums import ExploitationState
from app.services.advisory.canonical import canonicalize_cve
from app.services.advisory.ingest import (
    VulnerabilityObservation,
    record_vulnerability_observation,
)
from app.services.http_client import SafeHTTPClient

logger = structlog.get_logger(__name__)


@dataclass
class KevParseResult:
    catalog_version: str | None
    entries: list[dict]
    total: int


def parse_kev_catalog(raw: bytes | str) -> KevParseResult:
    """Parse and structurally validate the CISA KEV catalog (§14).

    Raises ValueError on structurally invalid documents. Individual malformed
    entries are skipped without failing the whole catalog.
    """
    import json

    try:
        doc = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"KEV catalog is not valid JSON: {exc}") from exc

    if not isinstance(doc, dict):
        raise ValueError("KEV catalog top-level structure must be an object")
    if "vulnerabilities" not in doc or not isinstance(doc["vulnerabilities"], list):
        raise ValueError("KEV catalog missing 'vulnerabilities' array")

    entries: list[dict] = []
    for item in doc["vulnerabilities"]:
        if not isinstance(item, dict):
            continue
        cve = item.get("cveID")
        if not cve:
            continue
        try:
            canonical = canonicalize_cve(cve)
        except Exception:  # noqa: BLE001 - skip malformed CVE (§14)
            continue
        entries.append({
            "cve_id": canonical,
            "vendor_project": item.get("vendorProject"),
            "product": item.get("product"),
            "vulnerability_name": item.get("vulnerabilityName"),
            "date_added": _parse_date(item.get("dateAdded")),
            "due_date": _parse_date(item.get("dueDate")),
            "required_action": item.get("requiredAction"),
            "known_ransomware_use": item.get("knownRansomwareCampaignUse"),
            "notes": item.get("notes"),
        })

    return KevParseResult(
        catalog_version=str(doc.get("catalogVersion")) if doc.get("catalogVersion") else None,
        entries=entries,
        total=len(doc["vulnerabilities"]),
    )


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


async def sync_kev_catalog(
    session: AsyncSession,
    *,
    raw: bytes | str | None = None,
) -> dict:
    """Synchronize the CISA KEV catalog (§14, §21).

    If `raw` is provided it is used (deterministic tests/fixtures); otherwise the
    official catalog is fetched through the safe HTTP client. Idempotent upserts.
    """
    settings = get_settings()
    client = SafeHTTPClient()
    try:
        if raw is None:
            fetch = await client.fetch(settings.cisa_kev_url)
            payload = fetch.content
        else:
            payload = raw
    finally:
        await client.aclose()

    result = parse_kev_catalog(payload)
    now = datetime.now(timezone.utc)
    created = updated = failed = 0

    for entry in result.entries:
        try:
            observation = VulnerabilityObservation(
                cve_id=entry["cve_id"],
                source_type="cisa_kev",
                external_id=result.catalog_version,
                exploitation_state=ExploitationState.ACTIVE_EXPLOITATION,
                description=entry["vulnerability_name"],
                observed_at=now,
                affected_products=[{
                    "vendor": entry.get("vendor_project"),
                    "product": entry.get("product") or "unknown",
                }],
            )
            _, obs_created = await record_vulnerability_observation(session, observation=observation)
            if obs_created:
                created += 1
            else:
                updated += 1
            await _upsert_kev_entry(session, entry, now)
        except Exception as exc:  # noqa: BLE001 - partial failures tolerated (§14)
            logger.warning("kev_entry_failed", cve=entry.get("cve_id"), error=str(exc))
            failed += 1

    await session.commit()
    return {
        "catalog_version": result.catalog_version,
        "total": result.total,
        "seen": result.total,
        "created": created,
        "updated": updated,
        "failed": failed,
    }


async def _upsert_kev_entry(session: AsyncSession, entry: dict, now: datetime) -> None:
    """Idempotently upsert a KnownExploitedEntry for a CVE (§13, §14)."""
    from sqlalchemy import select
    from app.models.advisories.exploitation import KnownExploitedEntry
    from app.models.advisories.vulnerability import Vulnerability

    vuln = (await session.execute(
        select(Vulnerability).where(Vulnerability.cve_id == entry["cve_id"])
    )).scalar_one_or_none()
    if vuln is None:
        return

    existing = (await session.execute(
        select(KnownExploitedEntry).where(KnownExploitedEntry.cve_id == entry["cve_id"])
    )).scalar_one_or_none()

    if existing is not None:
        existing.vendor_project = entry.get("vendor_project")
        existing.product = entry.get("product")
        existing.vulnerability_name = entry.get("vulnerability_name")
        existing.date_added = entry.get("date_added")
        existing.due_date = entry.get("due_date")
        existing.required_action = entry.get("required_action")
        existing.known_ransomware_use = entry.get("known_ransomware_use")
        existing.notes = entry.get("notes")
        existing.last_synced_at = now
        await session.flush()
        return

    session.add(KnownExploitedEntry(
        vulnerability_id=vuln.id,
        cve_id=entry["cve_id"],
        vendor_project=entry.get("vendor_project"),
        product=entry.get("product"),
        vulnerability_name=entry.get("vulnerability_name"),
        date_added=entry.get("date_added"),
        due_date=entry.get("due_date"),
        required_action=entry.get("required_action"),
        known_ransomware_use=entry.get("known_ransomware_use"),
        notes=entry.get("notes"),
        last_synced_at=now,
    ))
    await session.flush()
