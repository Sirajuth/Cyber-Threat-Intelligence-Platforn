"""ORM model package. Import all models so Alembic can discover metadata."""

from app.models.source import Source
from app.models.collection_job import CollectionJob
from app.models.collection_attempt import CollectionAttempt
from app.models.article import Article
from app.models.article_observation import ArticleObservation
from app.models.duplicate_candidate import DuplicateCandidate
from app.models.research_task import ResearchTask
from app.models.report_template import ReportTemplate
from app.models.report_template_version import ReportTemplateVersion
from app.models.report import Report
from app.models.report_document_revision import ReportDocumentRevision
from app.models.generation_attempt import GenerationAttempt
from app.models.outbox_event import OutboxEvent
from app.models.audit_log import AuditLog
import app.models.intelligence  # noqa: F401 - register intelligence models for Alembic
import app.models.advisories  # noqa: F401 - register advisory/vulnerability models for Alembic
import app.models.research  # noqa: F401 - register research models for Alembic

__all__ = [
    "Source",
    "CollectionJob",
    "CollectionAttempt",
    "Article",
    "ArticleObservation",
    "DuplicateCandidate",
    "ResearchTask",
    "ReportTemplate",
    "ReportTemplateVersion",
    "Report",
    "ReportDocumentRevision",
    "GenerationAttempt",
    "OutboxEvent",
    "AuditLog",
]
