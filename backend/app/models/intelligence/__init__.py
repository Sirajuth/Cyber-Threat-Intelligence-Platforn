"""Intelligence classification & entity models (Milestone 3).

Import all modules so Alembic autogenerate discovers the full metadata.
"""

from app.models.intelligence.taxonomy import IntelligenceTaxonomy, ClassificationRuleSet, ClassificationRule
from app.models.intelligence.classification import ArticleClassification, ClassificationEvidence
from app.models.intelligence.entity import IntelligenceEntity, EntityAlias
from app.models.intelligence.mention import ArticleEntityMention
from app.models.intelligence.indicator import Indicator, ArticleIndicatorObservation
from app.models.intelligence.relationship import RelationshipObservation
from app.models.intelligence.processing import ArticleProcessingRun

__all__ = [
    "IntelligenceTaxonomy",
    "ClassificationRuleSet",
    "ClassificationRule",
    "ArticleClassification",
    "ClassificationEvidence",
    "IntelligenceEntity",
    "EntityAlias",
    "ArticleEntityMention",
    "Indicator",
    "ArticleIndicatorObservation",
    "RelationshipObservation",
    "ArticleProcessingRun",
]
