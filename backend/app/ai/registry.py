"""AI service registry - resolves the single configured provider."""

from __future__ import annotations

from functools import lru_cache

from app.ai.interface import AIConfig, AIService, NullAIService
from app.config import get_settings


@lru_cache(maxsize=1)
def get_ai_service() -> AIService:
    """Return the configured AI service, or a fail-closed NullAIService.

    Only one provider/model is used at a time. A concrete provider client is
    registered here once a provider has been selected and authorized.
    """
    settings = get_settings()
    if settings.ai_provider and settings.ai_model:
        config = AIConfig(
            provider=settings.ai_provider,
            model=settings.ai_model,
            api_key=settings.ai_api_key,
            base_url=settings.ai_base_url or None,
        )
        # Deferred milestone: register the concrete provider client here once a
        # provider is selected and authorized. NullAIService fails closed until then.
        return NullAIService(config)
    return NullAIService()
