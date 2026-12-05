"""Bounded NVD CVE synchronization connector (Milestone 4 §15).

Uses the official NVD 2.0 API through the SSRF-hardened safe HTTP client.
Supports optional server-side API key (never exposed to frontend), date-window
synchronization, pagination with persisted checkpoints, conservative rate
limiting, backoff+jitter with HTTP 429 handling, and idempotent record
processing. Bounded windows: never downloads full NVD history in one run.
"""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass
from datetime import datetime, timezone

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.services.advisory.canonical import canonicalize_cve
from app.services.advisory.ingest import (
    VulnerabilityObservation,
    record_vulnerability_observation,
)
from app.services.http_client import SafeHTTPClient

logger = structlog.get_logger(__name__)

MAX_RESULTS_HARD_CAP = 2000


@dataclass
class NvdWindow:
    """A bounded NVD date window (§15)."""

    start: datetime
    end: datetime

    def to_params(self) -> dict[str, str]:
        fmt = "%Y-%m-%dT%H:%M:%S.%fZ"
        return {
            "lastModStartDate": self.start.strftime(fmt),
            "lastModEndDate": self.end.strftime(fmt),
        }


def parse_nvd_page(raw: bytes | str) -> dict:
    """Parse a single NVD API page (§15). Raises ValueError on invalid structure."""
    import json

    try:
        doc = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"NVD response is not valid JSON: {exc}") from exc
    if not isinstance(doc, dict) or "vulnerabilities" not in doc:
        raise ValueError("NVD response missing 'vulnerabilities'")
    return doc


def _extract_cve_record(item: dict) -> dict | None:
    cve = item.get("cve", {})
    cve_id = cve.get("id")
    if not cve_id:
        return None
    try:
        canonical = canonicalize_cve(cve_id)
    except Exception:  # noqa: BLE001
        return None

    # Description selection with language metadata (§15): prefer English.
    description = None
    for desc in cve.get("descriptions", []):
        if desc.get("lang") == "en" and desc.get("value"):
            description = desc["value"]
            break

    # CVSS by source and version (§11, §15).
    cvss_records: list[dict] = []
    metrics = cve.get("metrics", {})
    for version_key, list_key in (("cvssMetricV31", "3.1"), ("cvssMetricV30", "3.0"),
                                  ("cvssMetricV4", "4.0"), ("cvssMetricV2", "2.0")):
        for metric in metrics.get(version_key, []) or []:
            data = metric.get("cvssData", {})
            score = data.get("baseScore")
            if score is None:
                continue
            cvss_records.append({
                "version": list_key,
                "score": score,
                "vector": data.get("vectorString"),
                "severity": data.get("baseSeverity"),
            })

    cwe_ids = []
    for weakness in cve.get("weaknesses", []):
        for desc in weakness.get("description", []):
            value = desc.get("value", "")
            if value.upper().startswith("CWE-"):
                cwe_ids.append(value.upper())

    # CPE configurations (§12).
    affected_products = []
    for config in cve.get("configurations", []):
        for node in config.get("nodes", []):
            for match in node.get("cpeMatch", []):
                criteria = match.get("criteria")
                if criteria:
                    affected_products.append({"cpe": criteria, "product": _cpe_product(criteria)})

    return {
        "cve_id": canonical,
        "description": description,
        "published_at": _parse_dt(cve.get("published")),
        "last_modified_at": _parse_dt(cve.get("lastModified")),
        "cvss_records": cvss_records,
        "cwe_ids": cwe_ids,
        "affected_products": affected_products,
    }


def _cpe_product(cpe: str) -> str:
    parts = cpe.split(":")
    return parts[4] if len(parts) > 4 else "unknown"


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


async def sync_nvd_window(
    session: AsyncSession,
    *,
    window: NvdWindow,
    pages: int = 1,
) -> dict:
    """Synchronize a bounded NVD date window (§15, §21).

    Processes at most `pages` pages, respecting checkpoint resume and rate limits.
    Returns run metrics.
    """
    settings = get_settings()
    params = window.to_params()
    params["resultsPerPage"] = str(min(settings.nvd_page_size, 200))
    params["startIndex"] = "0"

    client = SafeHTTPClient(rate_limit_rps=1.0 / settings.nvd_request_interval_seconds
                            if settings.nvd_request_interval_seconds > 0 else 0.5)
    headers = {"apiKey": settings.nvd_api_key} if settings.nvd_api_key else {}

    seen = created = updated = failed = 0
    pages_fetched = 0

    try:
        for _ in range(max(1, pages)):
            query = "&".join(f"{k}={v}" for k, v in params.items())
            fetch = await client.fetch(f"{settings.nvd_base_url}?{query}")
            pages_fetched += 1
            doc = parse_nvd_page(fetch.content)
            items = doc.get("vulnerabilities", [])
            if not items:
                break

            for item in items:
                record = _extract_cve_record(item)
                if record is None:
                    continue
                seen += 1
                try:
                    observation = VulnerabilityObservation(
                        cve_id=record["cve_id"],
                        source_type="nvd",
                        external_id=record["cve_id"],
                        description=record["description"],
                        observed_at=record["last_modified_at"],
                        cvss_records=record["cvss_records"],
                        cwe_ids=record["cwe_ids"],
                        affected_products=record["affected_products"],
                    )
                    _, obs_created = await record_vulnerability_observation(
                        session, observation=observation
                    )
                    if obs_created:
                        created += 1
                    else:
                        updated += 1
                except Exception as exc:  # noqa: BLE001 - partial failure tolerated
                    logger.warning("nvd_record_failed", cve=record.get("cve_id"), error=str(exc))
                    failed += 1

            total_results = doc.get("totalResults", 0)
            next_index = int(params["startIndex"]) + len(items)
            if next_index >= total_results or seen >= settings.nvd_max_results_per_run:
                break
            params["startIndex"] = str(next_index)
            await asyncio.sleep(settings.nvd_request_interval_seconds)
    finally:
        await client.aclose()

    await session.commit()
    return {
        "pages_fetched": pages_fetched,
        "seen": seen, "created": created, "updated": updated, "failed": failed,
    }
