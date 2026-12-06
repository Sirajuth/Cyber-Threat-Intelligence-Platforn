"""Enumerations shared across models."""

from __future__ import annotations

from enum import StrEnum


class SourceType(StrEnum):
    RSS = "rss"
    ATOM = "atom"
    API = "api"
    WEBSITE = "website"
    MANUAL = "manual"


class SourceStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    DEGRADED = "degraded"
    DISABLED = "disabled"


class ReliabilityTier(StrEnum):
    AUTHORITATIVE = "authoritative"
    ESTABLISHED = "established"
    SECONDARY = "secondary"
    UNKNOWN = "unknown"


class RobotsPolicy(StrEnum):
    RESPECT = "respect"
    IGNORE = "ignore"


class CollectionTrigger(StrEnum):
    SCHEDULED = "scheduled"
    MANUAL = "manual"
    URL_SUBMISSION = "url_submission"
    MANUAL_ENTRY = "manual_entry"
    RETRY = "retry"


class AttemptStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"


class DuplicateReviewState(StrEnum):
    PENDING = "pending"
    CONFIRMED_DUPLICATE = "confirmed_duplicate"
    DISMISSED = "dismissed"


class CollectionStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ArticleStatus(StrEnum):
    NEW = "new"
    PROCESSED = "processed"
    CLASSIFIED = "classified"
    ARCHIVED = "archived"


class ResearchStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    AWAITING_REVIEW = "awaiting_review"


class ReportStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ApprovalStatus(StrEnum):
    NOT_REQUIRED = "not_required"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"


class ResearchType(StrEnum):
    TOPIC = "topic"
    THREAT = "threat"
    INCIDENT = "incident"
    MALWARE = "malware"
    APT = "apt"
    CAMPAIGN = "campaign"
    VULNERABILITY = "vulnerability"
    ADVISORY = "advisory"
    ACTOR = "actor"


class OutboxStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    DEAD_LETTER = "dead_letter"


# ---------------------------------------------------------------------------
# Milestone 3 — Intelligence Classification & Entity Foundation
# ---------------------------------------------------------------------------


class IntelligenceCategory(StrEnum):
    """Versioned intelligence taxonomy categories (§8). Centralized here."""

    MALWARE = "malware"
    RANSOMWARE = "ransomware"
    APT = "apt"
    THREAT_ACTOR = "threat_actor"
    CYBER_CAMPAIGN = "cyber_campaign"
    SECURITY_INCIDENT = "security_incident"
    DATA_BREACH = "data_breach"
    VULNERABILITY = "vulnerability"
    SECURITY_ADVISORY = "security_advisory"
    AI_DRIVEN_THREAT = "ai_driven_threat"
    GENERAL_CYBERSECURITY_NEWS = "general_cybersecurity_news"
    UNCLASSIFIED = "unclassified"


class ConfidenceBand(StrEnum):
    """Deterministic rule-score bands, NOT measured probabilities (§10)."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INSUFFICIENT = "insufficient"


class ReviewState(StrEnum):
    """Review workflow states (§18)."""

    PENDING_REVIEW = "pending_review"
    AUTO_ACCEPTED = "auto_accepted"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


class EntityType(StrEnum):
    """Canonical intelligence entity types (§12)."""

    MALWARE = "malware"
    RANSOMWARE = "ransomware"
    THREAT_ACTOR = "threat_actor"
    APT_GROUP = "apt_group"
    CAMPAIGN = "campaign"
    ORGANIZATION = "organization"
    PRODUCT = "product"
    VULNERABILITY = "vulnerability"
    ATTACK_TECHNIQUE = "attack_technique"
    COUNTRY = "country"
    REGION = "region"
    INDUSTRY_SECTOR = "industry_sector"
    TOOL = "tool"
    INDICATOR = "indicator"


class AliasType(StrEnum):
    """Entity alias types (§13)."""

    OFFICIAL_NAME = "official_name"
    COMMON_ALIAS = "common_alias"
    VENDOR_SPECIFIC = "vendor_specific"
    ACRONYM = "acronym"
    FORMER_NAME = "former_name"
    CANDIDATE = "candidate"


class AliasVerification(StrEnum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"


class EntityVerification(StrEnum):
    CANDIDATE = "candidate"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


class IndicatorType(StrEnum):
    """Conservative indicator types (§14.3)."""

    IPV4 = "ipv4"
    IPV6 = "ipv6"
    DOMAIN = "domain"
    URL = "url"
    EMAIL = "email"
    MD5 = "md5"
    SHA1 = "sha1"
    SHA256 = "sha256"


class RelationshipType(StrEnum):
    """Evidence-backed relationship predicates (§17)."""

    USES = "uses"
    TARGETS = "targets"
    AFFECTS = "affects"
    EXPLOITS = "exploits"
    ATTRIBUTED_TO = "attributed_to"
    ASSOCIATED_WITH = "associated_with"
    IMPERSONATES = "impersonates"
    DELIVERS = "delivers"
    COMMUNICATES_WITH = "communicates_with"
    MENTIONS = "mentions"


class ProcessingState(StrEnum):
    """Article processing run state (§19/§20)."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SUPERSEDED = "superseded"


class ExtractionMethod(StrEnum):
    """How a mention/indicator/relationship was produced (§14-§17)."""

    REGEX_CVE = "regex_cve"
    REGEX_ATTACK = "regex_attack"
    REGEX_INDICATOR = "regex_indicator"
    ALIAS_MATCH = "alias_match"
    RELATIONSHIP_PATTERN = "relationship_pattern"
    MANUAL = "manual"


class ArticleField(StrEnum):
    """Article fields where extraction/classification evidence may occur (§14-§16)."""

    TITLE = "title"
    TEXT = "text"
    ANY = "any"


# ---------------------------------------------------------------------------
# Milestone 4 — Security Advisory & Vulnerability Intelligence
# ---------------------------------------------------------------------------


class AdvisoryStatus(StrEnum):
    """Advisory lifecycle status."""

    DRAFT = "draft"
    PUBLISHED = "published"
    UPDATED = "updated"
    WITHDRAWN = "withdrawn"
    SUPERSEDED = "superseded"


class SyncKind(StrEnum):
    """Synchronization source kinds (deterministic, bounded)."""

    CISA_KEV = "cisa_kev"
    NVD_CVE = "nvd_cve"
    VENDOR_CANDIDATE = "vendor_candidate"


class SyncStatus(StrEnum):
    """Sync run state."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class CvssVersion(StrEnum):
    """CVSS scoring versions, attributed per source (§CVSS)."""

    V2 = "2.0"
    V3 = "3.1"
    V4 = "4.0"


class ExploitationState(StrEnum):
    """Known exploitation state, source-attributed (never fabricated)."""

    UNKNOWN = "unknown"
    NONE_REPORTED = "none_reported"
    POC_AVAILABLE = "poc_available"
    ACTIVE_EXPLOITATION = "active_exploitation"
    WEAPONIZED = "weaponized"


class VulnerabilitySourceType(StrEnum):
    """Origin of a vulnerability observation (authoritative vs secondary)."""

    NVD = "nvd"
    CISA_KEV = "cisa_kev"
    VENDOR = "vendor"
    ARTICLE = "article"
    MANUAL = "manual"


# ---------------------------------------------------------------------------
# Milestone 5 — Intelligence Research, Evidence Synthesis, AI Gateway
# ---------------------------------------------------------------------------


class AdapterType(StrEnum):
    """AI provider adapter type (§1). Provider-agnostic; extensible."""

    DISABLED = "disabled"
    OPENAI_COMPATIBLE = "openai_compatible"


class CredentialSource(StrEnum):
    """Where a provider credential is stored (AI Provider Configuration).

    ENCRYPTED_DATABASE is the default and easiest workflow: the API key is
    entered through the UI and stored encrypted at rest. ENVIRONMENT_REFERENCE
    is the optional advanced mode, resolving a server-side env var at runtime.
    """

    ENCRYPTED_DATABASE = "encrypted_database"
    ENVIRONMENT_REFERENCE = "environment_reference"


class ResearchExecutionMode(StrEnum):
    """How a research revision produced its synthesis."""

    DETERMINISTIC = "deterministic"
    AI_ASSISTED = "ai_assisted"


class EvidenceKind(StrEnum):
    """Evidence packet item provenance."""

    ARTICLE = "article"
    ADVISORY = "advisory"
    VULNERABILITY = "vulnerability"
    INDICATOR = "indicator"


class ClaimState(StrEnum):
    """Claim ledger state (§claim ledger)."""

    PROPOSED = "proposed"
    SUPPORTED = "supported"
    CONTRADICTED = "contradicted"
    UNCORROBORATED = "uncorroborated"


class DatePrecision(StrEnum):
    """Timeline date precision (§synthesis contract)."""

    EXACT = "EXACT"
    DAY = "DAY"
    MONTH = "MONTH"
    YEAR = "YEAR"
    UNKNOWN = "UNKNOWN"


class Confidence(StrEnum):
    """Confidence band shared with synthesis (§synthesis contract)."""

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    INSUFFICIENT = "INSUFFICIENT"


class ResolutionState(StrEnum):
    """Contradiction resolution state (§synthesis contract)."""

    OPEN = "OPEN"
    RESOLVED = "RESOLVED"
    UNRESOLVED = "UNRESOLVED"


class Importance(StrEnum):
    """Information-gap importance (§synthesis contract)."""

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class GapStatus(StrEnum):
    """Information-gap status (§synthesis contract)."""

    OPEN = "OPEN"
    CLOSED = "CLOSED"


# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Milestone 6 — Professional Report Templates & DOCX Generation
# ---------------------------------------------------------------------------


class PublicationState(StrEnum):
    """Document publication state (never auto-published/distributed; §2, §4)."""

    UNPUBLISHED = "unpublished"
    SCHEDULED = "scheduled"
    PUBLISHED = "published"
    WITHDRAWN = "withdrawn"


class TemplateState(StrEnum):
    """Report template lifecycle state (§4 activation/retirement)."""

    DRAFT = "draft"
    ACTIVE = "active"
    RETIRED = "retired"


class DocumentValidation(StrEnum):
    """Generated-document validation result (§4 file-integrity validation)."""

    PENDING = "pending"
    VALID = "valid"
    INVALID = "invalid"
