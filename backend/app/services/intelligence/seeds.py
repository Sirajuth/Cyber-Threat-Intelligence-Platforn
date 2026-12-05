"""Conservative versioned seed data (Milestone 3 §28).

Seeds the taxonomy, initial English + Indonesian classification rules, and a
small curated alias fixture. Idempotent: creates only if the version is absent.
Separate from production; no unverified real-world attribution as confirmed data.
"""

from __future__ import annotations

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import IntelligenceCategory
from app.models.intelligence.entity import EntityAlias, IntelligenceEntity
from app.models.intelligence.taxonomy import (
    ClassificationRule,
    ClassificationRuleSet,
    IntelligenceTaxonomy,
)
from app.services.intelligence.taxonomy import (
    CLASSIFICATION_RULE_SET_VERSION,
    TAXONOMY_VERSION,
)

logger = structlog.get_logger(__name__)

TAXONOMY_CATEGORIES = [c.value for c in IntelligenceCategory]

# Initial conservative English rules. Patterns are validated by the engine.
ENGLISH_RULES: list[dict] = [
    {
        "rule_id": "EN_RANSOMWARE_001",
        "name": "Ransomware incident",
        "target_category": "ransomware",
        "weight": 2.0,
        "priority": 10,
        "definition": {
            "positive": [{"id": "rw", "terms": [r"ransomware"], "field": "any"}],
            "required_any": [["encrypt", "ransom", "payment", "decrypt"]],
            "field_scope": "any",
            "min_matches": 1,
        },
    },
    {
        "rule_id": "EN_MALWARE_001",
        "name": "Malware discussion",
        "target_category": "malware",
        "weight": 1.5,
        "priority": 20,
        "definition": {
            "positive": [{"id": "mw", "terms": [r"malware", r"\bvirus\b", r"trojan", r"backdoor"], "field": "any"}],
            "required_any": [["sample", "variant", "family", "campaign", "infection", "payload"]],
            "negative": ["virus scan", "antivirus update"],
            "field_scope": "any",
            "min_matches": 1,
        },
    },
    {
        "rule_id": "EN_VULN_001",
        "name": "Vulnerability (CVE present)",
        "target_category": "vulnerability",
        "weight": 2.0,
        "priority": 10,
        "definition": {
            "positive": [{"id": "cve", "terms": [r"CVE-\d{4}-\d{4,7}"], "field": "any"}],
            "field_scope": "any",
            "min_matches": 1,
        },
    },
    {
        "rule_id": "EN_APT_001",
        "name": "APT activity",
        "target_category": "apt",
        "weight": 1.5,
        "priority": 20,
        "definition": {
            "positive": [{"id": "apt", "terms": [r"\bAPT\s?\d{2}\b", r"advanced persistent threat"], "field": "any"}],
            "field_scope": "any",
            "min_matches": 1,
        },
    },
    {
        "rule_id": "EN_ADVISORY_001",
        "name": "Security advisory",
        "target_category": "security_advisory",
        "weight": 1.5,
        "priority": 20,
        "definition": {
            "positive": [{"id": "adv", "terms": [r"security advisory", r"advisory", r"patch now", r"security update"], "field": "any"}],
            "required_any": [["vendor", "release", "cve", "patch", "update"]],
            "field_scope": "any",
            "min_matches": 1,
        },
    },
    {
        "rule_id": "EN_BREACH_001",
        "name": "Data breach",
        "target_category": "data_breach",
        "weight": 1.5,
        "priority": 20,
        "definition": {
            "positive": [{"id": "br", "terms": [r"data breach", r"\bbreach\b", r"exposed records", r"records leaked"], "field": "any"}],
            "required_any": [["records", "customers", "users", "data"]],
            "field_scope": "any",
            "min_matches": 1,
        },
    },
    {
        "rule_id": "EN_AI_THREAT_001",
        "name": "AI-driven threat",
        "target_category": "ai_driven_threat",
        "weight": 1.5,
        "priority": 30,
        "definition": {
            "positive": [{"id": "ai", "terms": [r"\bAI\b", r"artificial intelligence", r"\bLLM\b", r"deepfake"], "field": "any"}],
            "required_any": [["attack", "malware", "phishing", "threat", "abuse", "weaponiz"]],
            "field_scope": "any",
            "min_matches": 1,
        },
    },
]

# Initial conservative Indonesian rules.
INDONESIAN_RULES: list[dict] = [
    {
        "rule_id": "ID_RANSOMWARE_001",
        "name": "Insiden ransomware",
        "target_category": "ransomware",
        "weight": 2.0,
        "priority": 10,
        "definition": {
            "positive": [{"id": "rw", "terms": [r"ransomware"], "field": "any"}],
            "required_any": [["enkripsi", "terenkripsi", "tebusan", "menebus"]],
            "field_scope": "any",
            "min_matches": 1,
        },
    },
    {
        "rule_id": "ID_VULN_001",
        "name": "Kerentanan (CVE)",
        "target_category": "vulnerability",
        "weight": 2.0,
        "priority": 10,
        "definition": {
            "positive": [{"id": "cve", "terms": [r"CVE-\d{4}-\d{4,7}"], "field": "any"}],
            "field_scope": "any",
            "min_matches": 1,
        },
    },
    {
        "rule_id": "ID_BREACH_001",
        "name": "Kebocoran data",
        "target_category": "data_breach",
        "weight": 1.5,
        "priority": 20,
        "definition": {
            "positive": [{"id": "br", "terms": [r"kebocoran data", r"bocorkan data", r"data bocor"], "field": "any"}],
            "field_scope": "any",
            "min_matches": 1,
        },
    },
]

# Small curated alias fixture (public, well-known, non-attributive). Candidate-only.
CURATED_ALIASES: list[tuple[str, str, str, str]] = [
    # (entity_type, canonical_name, alias, alias_type)
    ("tool", "Cobalt Strike", "Cobalt Strike", "official_name"),
    ("tool", "Cobalt Strike", "CobaltStrike", "common_alias"),
    ("tool", "Mimikatz", "Mimikatz", "official_name"),
    ("product", "OpenSSL", "OpenSSL", "official_name"),
    ("organization", "CISA", "CISA", "acronym"),
    ("organization", "CISA", "Cybersecurity and Infrastructure Security Agency", "official_name"),
]


async def seed_intelligence(session: AsyncSession) -> dict:
    """Seed taxonomy, rules, and curated aliases idempotently (§28)."""
    # Taxonomy
    tax_exists = (await session.execute(
        select(IntelligenceTaxonomy).where(IntelligenceTaxonomy.version == TAXONOMY_VERSION)
    )).scalar_one_or_none()
    if tax_exists is None:
        session.add(IntelligenceTaxonomy(
            version=TAXONOMY_VERSION, name="Initial CTI taxonomy",
            categories=TAXONOMY_CATEGORIES, is_active=True,
        ))
        await session.flush()

    # Rule sets (one per language) + rules
    created_rules = 0
    for language, rules in (("en", ENGLISH_RULES), ("id", INDONESIAN_RULES)):
        rs = (await session.execute(
            select(ClassificationRuleSet).where(
                ClassificationRuleSet.version == CLASSIFICATION_RULE_SET_VERSION,
                ClassificationRuleSet.language == language,
            )
        )).scalar_one_or_none()
        if rs is None:
            rs = ClassificationRuleSet(
                version=CLASSIFICATION_RULE_SET_VERSION,
                name=f"Initial {language} rules",
                taxonomy_version=TAXONOMY_VERSION, language=language, is_active=True,
            )
            session.add(rs)
            await session.flush()
        for spec in rules:
            exists = (await session.execute(
                select(ClassificationRule).where(
                    ClassificationRule.rule_set_id == rs.id,
                    ClassificationRule.rule_id == spec["rule_id"],
                )
            )).scalar_one_or_none()
            if exists is None:
                session.add(ClassificationRule(
                    rule_set_id=rs.id, rule_id=spec["rule_id"], name=spec["name"],
                    target_category=spec["target_category"], weight=spec.get("weight", 1.0),
                    priority=spec.get("priority", 100), definition=spec["definition"],
                    enabled=True,
                ))
                created_rules += 1
    await session.flush()

    # Curated aliases (candidate verification, never confirmed attribution)
    created_aliases = 0
    for entity_type, canonical, alias_text, alias_type in CURATED_ALIASES:
        from app.services.intelligence.entities import normalize_alias
        normalized = normalize_alias(canonical)
        entity = (await session.execute(
            select(IntelligenceEntity).where(
                IntelligenceEntity.entity_type == entity_type,
                IntelligenceEntity.normalized_name == normalized,
                IntelligenceEntity.is_active.is_(True),
            )
        )).scalar_one_or_none()
        if entity is None:
            entity = IntelligenceEntity(
                entity_type=entity_type, canonical_name=canonical, normalized_name=normalized,
                verification_state="candidate",
            )
            session.add(entity)
            await session.flush()
        alias_norm = normalize_alias(alias_text)
        alias_exists = (await session.execute(
            select(EntityAlias).where(
                EntityAlias.entity_id == entity.id,
                EntityAlias.normalized_alias == alias_norm,
                EntityAlias.alias_type == alias_type,
            )
        )).scalar_one_or_none()
        if alias_exists is None:
            session.add(EntityAlias(
                entity_id=entity.id, alias_text=alias_text, normalized_alias=alias_norm,
                alias_type=alias_type, verification_state="unverified", source="seed",
            ))
            created_aliases += 1

    await session.commit()
    return {"rules_created": created_rules, "aliases_created": created_aliases}
