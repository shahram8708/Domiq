"""AI provider factory for DOMIQ."""

from flask import current_app

from app.exceptions import AIProviderClientError
from app.services.ai_providers.base import AIProvider


def get_ai_provider() -> AIProvider:
    """Get the configured AI provider instance.

    Returns:
        The active AIProvider implementation.

    Raises:
        AIProviderClientError: If the configured provider is unknown.
    """
    provider_name = current_app.config.get("AI_PROVIDER", "mock")

    if provider_name == "openai":
        from app.services.ai_providers.openai_provider import OpenAIProvider
        return OpenAIProvider()
    elif provider_name == "stability":
        from app.services.ai_providers.stability_provider import StabilityAIProvider
        return StabilityAIProvider()
    elif provider_name == "mock":
        from app.services.ai_providers.mock_provider import MockAIProvider
        return MockAIProvider()
    else:
        raise AIProviderClientError(
            f"Unknown AI provider: {provider_name}. Must be 'openai', 'stability', or 'mock'."
        )
