"""Mock AI provider for local development and testing."""

import io
import time
from decimal import Decimal

from flask import current_app

from app.services.ai_providers.base import AIProvider


class MockAIProvider(AIProvider):
    """AI provider that generates placeholder images without API calls."""

    def generate(self, prompt: str, params: dict) -> bytes:
        """Generate a mock image using Pillow.

        Args:
            prompt: The generation prompt (used for deterministic color).
            params: Generation parameters (unused for mock).

        Returns:
            Raw JPEG image bytes.
        """
        from PIL import Image, ImageDraw

        delay = 0
        try:
            delay = int(current_app.config.get("MOCK_AI_DELAY_SECONDS", 0))
        except RuntimeError:
            pass
        if delay > 0:
            time.sleep(delay)

        hue = abs(hash(prompt)) % 360
        r = int(128 + 64 * (hue / 360.0))
        g = int(128 + 64 * ((hue + 120) / 360.0 % 1))
        b = int(128 + 64 * ((hue + 240) / 360.0 % 1))
        bg_color = (r, g, b)

        img = Image.new("RGB", (512, 512), color=bg_color)
        draw = ImageDraw.Draw(img)
        draw.rectangle([50, 50, 462, 462], outline=(255, 255, 255), width=3)
        draw.text((150, 80), "DOMIQ AI MOCK", fill=(255, 255, 255))
        truncated_prompt = prompt[:40] if len(prompt) > 40 else prompt
        draw.text((80, 240), truncated_prompt, fill=(255, 255, 255))
        draw.text((160, 420), "Local Dev Only", fill=(200, 200, 200))

        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=85)
        return buffer.getvalue()

    def get_model_version(self) -> str:
        """Get the mock model version.

        Returns:
            The string 'mock-v1'.
        """
        return "mock-v1"

    def get_provider_name(self) -> str:
        """Get the provider name.

        Returns:
            The string 'mock'.
        """
        return "mock"

    def estimate_cost_sgd(self, params: dict) -> Decimal:
        """Return zero cost for mock provider.

        Args:
            params: Generation parameters (unused).

        Returns:
            Zero Decimal.
        """
        return Decimal("0.000000")

    def calculate_actual_cost_sgd(self, response_metadata: dict) -> Decimal:
        """Return zero actual cost for mock provider.

        Args:
            response_metadata: Response metadata (unused).

        Returns:
            Zero Decimal.
        """
        return Decimal("0.000000")
