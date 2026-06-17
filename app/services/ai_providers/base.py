"""Abstract base class for AI providers in DOMIQ."""

from abc import ABC, abstractmethod
from decimal import Decimal


class AIProvider(ABC):
    """Abstract base class defining the AI provider interface."""

    @abstractmethod
    def generate(self, prompt: str, params: dict) -> bytes:
        """Generate an image from a prompt.

        Args:
            prompt: The text prompt for image generation.
            params: Provider-specific generation parameters.

        Returns:
            Raw image bytes on success.

        Raises:
            AIProviderClientError: For 4xx-equivalent errors (no retry).
            AIProviderServerError: For 5xx-equivalent errors (retry eligible).
        """

    @abstractmethod
    def get_model_version(self) -> str:
        """Get the specific model identifier string.

        Returns:
            The model version string.
        """

    @abstractmethod
    def get_provider_name(self) -> str:
        """Get the provider name string.

        Returns:
            The provider name (e.g., 'openai', 'stability', 'mock').
        """

    @abstractmethod
    def estimate_cost_sgd(self, params: dict) -> Decimal:
        """Estimate the cost in SGD for one generation call.

        Args:
            params: Generation parameters.

        Returns:
            Estimated cost as Decimal in SGD.
        """

    @abstractmethod
    def calculate_actual_cost_sgd(self, response_metadata: dict) -> Decimal:
        """Calculate the actual cost in SGD after a successful generation.

        Args:
            response_metadata: Provider-specific response metadata.

        Returns:
            Actual cost as Decimal in SGD.
        """
