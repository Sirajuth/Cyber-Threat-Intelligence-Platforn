"""Milestone 5 — Research, Evidence Synthesis, and AI Gateway models.

Import all modules so Alembic autogenerate discovers the full metadata.
"""

from app.models.research.ai_provider import AIProviderProfile
from app.models.research.execution import ResearchExecution, ResearchSynthesisRecord
from app.models.research.evidence import EvidencePacket
from app.models.research.claims import (
    ResearchClaim,
    ClaimEvidenceLink,
    ResearchContradiction,
    ResearchInformationGap,
    SourceCoverage,
)

__all__ = [
    "AIProviderProfile",
    "ResearchExecution",
    "ResearchSynthesisRecord",
    "EvidencePacket",
    "ResearchClaim",
    "ClaimEvidenceLink",
    "ResearchContradiction",
    "ResearchInformationGap",
    "SourceCoverage",
]
