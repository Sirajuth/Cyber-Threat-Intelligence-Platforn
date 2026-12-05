"""Article schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from app.schemas.common import ORMModel, UuidStr


class ArticleResponse(ORMModel):
    id: UuidStr
    title: str
    url: str | None
    summary: str | None
    language: str
    category: str | None
    status: str
    threat_name: str | None
    affected_organization: str | None
    affected_country: str | None
    industry_sector: str | None
    associated_malware: str | None
    threat_actor: str | None
    attack_techniques: list | None
    mitre_references: list | None
    cve_identifiers: list | None
    published_at: datetime | None
    discovered_at: datetime
    created_at: datetime
