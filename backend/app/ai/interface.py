"""Provider-independent AI service interface.

The AI provider for the CTI application has not yet been selected
(PROMPT.md section 8). This module defines the single-provider interface the
application will use for classification, entity extraction, analysis,
research synthesis, report writing, and content validation.

Constraints enforced by design here:
- One provider and one model at a time once configured.
- No parallel multi-model execution.
- No multi-agent architecture, no orchestration framework.

No actual provider is integrated in this Foundation milestone. The concrete
client is added later without changing these call sites.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class AIConfig:
    """Configuration for a single selected AI provider and model."""

    provider: str
    model: str
    api_key: str
    base_url: str | None = None


@dataclass
class AIResponse:
    """Normalized response returned by an AI provider."""

    content: str
    model: str
    provider: str


@runtime_checkable
class AIService(Protocol):
    """Provider-independent interface implemented by a concrete AI client."""

    async def classify(self, text: str) -> AIResponse:
        """Classify collected content into intelligence categories."""
        ...

    async def extract_entities(self, text: str) -> AIResponse:
        """Extract structured intelligence metadata and entities."""
        ...

    async def analyze(self, text: str, context: str) -> AIResponse:
        """Produce intelligence analysis from collected content."""
        ...

    async def synthesize_research(self, sources: list[str], topic: str) -> AIResponse:
        """Synthesize research findings across multiple sources."""
        ...

    async def write_report_section(self, instructions: str, context: str) -> AIResponse:
        """Draft a report section following configured writing guidelines."""
        ...

    async def validate_content(self, content: str, evidence: list[str]) -> AIResponse:
        """Validate that generated content is supported by evidence."""
        ...


class AINotConfiguredError(RuntimeError):
    """Raised when an AI operation is attempted without a configured provider."""


class NullAIService:
    """Default service used before a provider is selected.

    Fails closed: any AI operation raises AINotConfiguredError rather than
    silently producing ungrounded content.
    """

    def __init__(self, config: AIConfig | None = None) -> None:
        self._config = config

    @property
    def is_configured(self) -> bool:
        return bool(self._config and self._config.provider and self._config.model)

    def _require_config(self) -> AIConfig:
        if not self.is_configured:
            raise AINotConfiguredError(
                "No AI provider is configured. Select a provider and model before "
                "using AI features (see PROMPT.md section 8)."
            )
        assert self._config is not None
        return self._config

    async def classify(self, text: str) -> AIResponse:
        cfg = self._require_config()
        raise AINotConfiguredError(f"AI provider {cfg.provider!r} client not yet integrated.")

    async def extract_entities(self, text: str) -> AIResponse:
        cfg = self._require_config()
        raise AINotConfiguredError(f"AI provider {cfg.provider!r} client not yet integrated.")

    async def analyze(self, text: str, context: str) -> AIResponse:
        cfg = self._require_config()
        raise AINotConfiguredError(f"AI provider {cfg.provider!r} client not yet integrated.")

    async def synthesize_research(self, sources: list[str], topic: str) -> AIResponse:
        cfg = self._require_config()
        raise AINotConfiguredError(f"AI provider {cfg.provider!r} client not yet integrated.")

    async def write_report_section(self, instructions: str, context: str) -> AIResponse:
        cfg = self._require_config()
        raise AINotConfiguredError(f"AI provider {cfg.provider!r} client not yet integrated.")

    async def validate_content(self, content: str, evidence: list[str]) -> AIResponse:
        cfg = self._require_config()
        raise AINotConfiguredError(f"AI provider {cfg.provider!r} client not yet integrated.")
