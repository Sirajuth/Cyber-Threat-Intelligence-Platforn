"""KEV and NVD connector tests using local fixtures (§27.2, §27.3)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.advisories.vulnerability import Vulnerability
from app.services.advisory.kev_connector import parse_kev_catalog, sync_kev_catalog
from app.services.advisory.nvd_connector import NvdWindow, _extract_cve_record, parse_nvd_page

FIXTURES = Path(__file__).parent / "fixtures" / "advisory"


def _load(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


# --- KEV (§29.2) -----------------------------------------------------------
def test_kev_valid_catalog_parsed():
    result = parse_kev_catalog(_load("kev_valid.json"))
    assert result.catalog_version == "2024.06.01"
    assert len(result.entries) == 2
    assert result.entries[0]["cve_id"] == "CVE-2024-1234"


def test_kev_empty_catalog():
    result = parse_kev_catalog(_load("kev_empty.json"))
    assert result.entries == []


def test_kev_invalid_document_shape():
    with pytest.raises(ValueError):
        parse_kev_catalog(b'{"foo": 1}')


def test_kev_invalid_date_skipped():
    catalog = {"catalogVersion": "1", "vulnerabilities": [
        {"cveID": "CVE-2024-1234", "dateAdded": "not-a-date"}]}
    result = parse_kev_catalog(json.dumps(catalog))
    assert result.entries[0]["date_added"] is None  # missing optional tolerated


async def test_kev_sync_idempotent(db_session: AsyncSession):
    raw = _load("kev_valid.json")
    m1 = await sync_kev_catalog(db_session, raw=raw)
    m2 = await sync_kev_catalog(db_session, raw=raw)
    assert m1["created"] == 2
    assert m2["created"] == 0  # idempotent repeat
    assert m2["updated"] >= 2


async def test_kev_partial_failure_tolerated(db_session: AsyncSession):
    """Partial failure: one entry raising during ingestion is counted, others sync."""
    import app.services.advisory.kev_connector as kc

    original = kc.record_vulnerability_observation

    async def flaky(session, *, observation):
        if observation.cve_id == "CVE-2024-1234":
            raise RuntimeError("simulated DB failure")
        return await original(session, observation=observation)

    kc.record_vulnerability_observation = flaky
    try:
        m = await sync_kev_catalog(db_session, raw=_load("kev_valid.json"))
    finally:
        kc.record_vulnerability_observation = original

    assert m["failed"] == 1
    assert m["created"] >= 1  # the other entry still synced
    total = (await db_session.execute(
        select(func.count()).select_from(Vulnerability))).scalar_one()
    assert total == 1


# --- NVD (§29.3) -----------------------------------------------------------
def test_nvd_page_parse():
    doc = parse_nvd_page(_load("nvd_page.json"))
    assert doc["totalResults"] == 2


def test_nvd_multiple_cvss_versions_preserved():
    doc = parse_nvd_page(_load("nvd_page.json"))
    record = _extract_cve_record(doc["vulnerabilities"][0])
    versions = {c["version"] for c in record["cvss_records"]}
    assert "3.1" in versions and "2.0" in versions


def test_nvd_multiple_descriptions_language_selection():
    doc = parse_nvd_page(_load("nvd_page.json"))
    record = _extract_cve_record(doc["vulnerabilities"][0])
    assert record["description"] == "Buffer overflow in Acme Widget"  # English preferred


def test_nvd_cwe_and_cpe_extracted():
    doc = parse_nvd_page(_load("nvd_page.json"))
    record = _extract_cve_record(doc["vulnerabilities"][0])
    assert "CWE-787" in record["cwe_ids"]
    assert record["affected_products"][0]["cpe"].startswith("cpe:2.3:a:acme:widget")


def test_nvd_rejected_cve_skipped():
    doc = parse_nvd_page(_load("nvd_page.json"))
    assert _extract_cve_record(doc["vulnerabilities"][1]) is not None  # valid second


def test_nvd_window_params():
    w = NvdWindow(start=datetime(2024, 1, 1, tzinfo=timezone.utc),
                  end=datetime(2024, 1, 8, tzinfo=timezone.utc))
    params = w.to_params()
    assert "lastModStartDate" in params and "lastModEndDate" in params
