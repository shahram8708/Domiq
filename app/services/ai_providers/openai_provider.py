"""OpenAI DALL-E AI provider for DOMIQ."""

import base64
from decimal import Decimal

from flask import current_app

from app.exceptions import AIProviderClientError, AIProviderServerError
from app.services.ai_providers.base import AIProvider


class OpenAIProvider(AIProvider):
    """AI provider using OpenAI DALL-E for image generation."""

    def __init__(self) -> None:
        """Initialize the OpenAI provider with API key from config."""
        import openai

        api_key = current_app.config.get("OPENAI_API_KEY")
        if not api_key:
            raise AIProviderClientError("OpenAI API key is not configured.")
        self._client = openai.OpenAI(api_key=api_key)
        self._model = "dall-e-3"
        self._default_size = "1024x1024"
        self._default_quality = "standard"

    def generate(self, prompt: str, params: dict) -> bytes:
        """Generate an image using DALL-E 3.

        Args:
            prompt: The text prompt.
            params: Optional overrides for size, quality.

        Returns:
            Decoded JPEG image bytes.

        Raises:
            AIProviderClientError: For 4xx errors (no retry).
            AIProviderServerError: For 5xx errors (retry eligible).
        """
        import openai

        size = params.get("size", self._default_size)
        quality = params.get("quality", self._default_quality)
        try:
            response = self._client.images.generate(
                model=self._model,
                prompt=prompt,
                size=size,
                quality=quality,
                response_format="b64_json",
                n=1,
            )
            b64_data = response.data[0].b64_json
            return base64.b64decode(b64_data)
        except openai.BadRequestError as exc:
            raise AIProviderClientError(f"OpenAI rejected the prompt: {exc.message}") from exc
        except openai.AuthenticationError as exc:
            raise AIProviderClientError("OpenAI API key is invalid.") from exc
        except openai.PermissionDeniedError as exc:
            raise AIProviderClientError("OpenAI content policy violation.") from exc
        except openai.RateLimitError as exc:
            raise AIProviderServerError("OpenAI rate limit reached. Will retry.") from exc
        except openai.APIConnectionError as exc:
            raise AIProviderServerError("Cannot connect to OpenAI API. Will retry.") from exc
        except openai.APIStatusError as exc:
            if exc.status_code >= 500:
                raise AIProviderServerError(f"OpenAI server error {exc.status_code}. Will retry.") from exc
            raise AIProviderClientError(f"OpenAI client error {exc.status_code}.") from exc
        except openai.OpenAIError as exc:
            raise AIProviderServerError(f"OpenAI error: {exc}") from exc

    def get_model_version(self) -> str:
        """Get the DALL-E model version.

        Returns:
            The string 'dall-e-3'.
        """
        return "dall-e-3"

    def get_provider_name(self) -> str:
        """Get the provider name.

        Returns:
            The string 'openai'.
        """
        return "openai"

    def estimate_cost_sgd(self, params: dict) -> Decimal:
        """Estimate generation cost in SGD.

        Args:
            params: Generation parameters.

        Returns:
            Estimated cost (~$0.040 USD * 1.35 SGD/USD).
        """
        return Decimal("0.054000")

    def calculate_actual_cost_sgd(self, response_metadata: dict) -> Decimal:
        """Calculate actual generation cost in SGD.

        Args:
            response_metadata: Response metadata.

        Returns:
            Actual cost (~$0.040 USD * 1.35 SGD/USD).
        """
        return Decimal("0.054000")
