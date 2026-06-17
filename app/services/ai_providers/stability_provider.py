"""Stability AI provider for DOMIQ."""

from decimal import Decimal

import requests
from flask import current_app

from app.exceptions import AIProviderClientError, AIProviderServerError
from app.services.ai_providers.base import AIProvider


class StabilityAIProvider(AIProvider):
    """AI provider using Stability AI for image generation."""

    def __init__(self) -> None:
        """Initialize the Stability AI provider."""
        self._api_key = current_app.config.get("STABILITY_API_KEY")
        if not self._api_key:
            raise AIProviderClientError("Stability AI API key is not configured.")
        self._base_url = "https://api.stability.ai"
        self._engine = "stable-diffusion-xl-1024-v1-0"

    def generate(self, prompt: str, params: dict) -> bytes:
        """Generate an image using Stability AI.

        Args:
            prompt: The text prompt.
            params: Optional generation parameters.

        Returns:
            Raw PNG image bytes.

        Raises:
            AIProviderClientError: For 4xx errors.
            AIProviderServerError: For 5xx errors or timeouts.
        """
        url = f"{self._base_url}/v1/generation/{self._engine}/text-to-image"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "image/png",
        }
        body = {
            "text_prompts": [{"text": prompt, "weight": 1.0}],
            "cfg_scale": params.get("cfg_scale", 7),
            "height": 1024,
            "width": 1024,
            "samples": 1,
            "steps": params.get("steps", 30),
        }
        try:
            response = requests.post(url, headers=headers, json=body, timeout=60)
            if response.status_code == 200:
                return response.content
            elif response.status_code in (400, 403, 422):
                try:
                    error_msg = response.json().get("message", str(response.status_code))
                except Exception:
                    error_msg = str(response.status_code)
                raise AIProviderClientError(f"Stability AI client error: {error_msg}")
            elif response.status_code == 429:
                raise AIProviderServerError("Stability AI rate limit reached. Will retry.")
            elif response.status_code >= 500:
                raise AIProviderServerError(
                    f"Stability AI server error: {response.status_code}. Will retry."
                )
            else:
                raise AIProviderClientError(
                    f"Stability AI unexpected status: {response.status_code}"
                )
        except requests.Timeout as exc:
            raise AIProviderServerError("Stability AI request timed out. Will retry.") from exc
        except requests.ConnectionError as exc:
            raise AIProviderServerError("Cannot connect to Stability AI. Will retry.") from exc

    def get_model_version(self) -> str:
        """Get the Stability AI model version.

        Returns:
            The engine identifier string.
        """
        return "stable-diffusion-xl-1024-v1-0"

    def get_provider_name(self) -> str:
        """Get the provider name.

        Returns:
            The string 'stability'.
        """
        return "stability"

    def estimate_cost_sgd(self, params: dict) -> Decimal:
        """Estimate generation cost in SGD.

        Args:
            params: Generation parameters.

        Returns:
            Estimated cost (~0.2 credits * $0.01 * 1.35).
        """
        return Decimal("0.002700")

    def calculate_actual_cost_sgd(self, response_metadata: dict) -> Decimal:
        """Calculate actual generation cost in SGD.

        Args:
            response_metadata: Response metadata.

        Returns:
            Actual cost.
        """
        return Decimal("0.002700")
