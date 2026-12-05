"""Security Advisory & Vulnerability Intelligence models (Milestone 4).

Import all modules so Alembic autogenerate discovers the full metadata.
"""

from app.models.advisories.vulnerability import Vulnerability, VulnerabilitySourceObservation
from app.models.advisories.advisory import Advisory, AdvisoryVersion, AdvisorySourceReference
from app.models.advisories.affected import AffectedProduct, CvssRecord, CweReference, CpeReference
from app.models.advisories.remediation import PatchInfo, MitigationInfo
from app.models.advisories.exploitation import KnownExploitedEntry
from app.models.advisories.sync import SyncRun, SyncCheckpoint

__all__ = [
    "Vulnerability",
    "VulnerabilitySourceObservation",
    "Advisory",
    "AdvisoryVersion",
    "AdvisorySourceReference",
    "AffectedProduct",
    "CvssRecord",
    "CweReference",
    "CpeReference",
    "PatchInfo",
    "MitigationInfo",
    "KnownExploitedEntry",
    "SyncRun",
    "SyncCheckpoint",
]
