"""HTML sanitization utilities using bleach for DOMIQ."""

from typing import Any, Optional

import bleach
from marshmallow import fields


def sanitize_html(
    text: str,
    allowed_tags: Optional[list] = None,
    strip: bool = True,
) -> Optional[str]:
    """Strip HTML tags from a string using bleach.

    Args:
        text: The input text to sanitize.
        allowed_tags: Optional list of allowed HTML tags. All tags stripped if None.
        strip: If True, strip disallowed tags. If False, escape them.

    Returns:
        The sanitized string, or None if input was None.
    """
    if text is None:
        return None
    if not isinstance(text, str):
        return text
    return bleach.clean(text, tags=allowed_tags or [], strip=strip)


def sanitize_text_field(value: str) -> str:
    """Strip all HTML and whitespace from a text field.

    Args:
        value: The text value to sanitize.

    Returns:
        The sanitized, stripped text string.
    """
    if value is None:
        return value
    cleaned = sanitize_html(str(value))
    return cleaned.strip() if cleaned else cleaned


class SanitizedStrField(fields.Str):
    """Custom Marshmallow string field that sanitizes HTML on deserialization."""

    def _deserialize(self, value: Any, attr: Optional[str], data: Optional[dict], **kwargs: Any) -> str:
        """Deserialize and sanitize the string value.

        Args:
            value: The raw value to deserialize.
            attr: The field attribute name.
            data: The raw input data.
            **kwargs: Additional keyword arguments.

        Returns:
            The deserialized and sanitized string.
        """
        result = super()._deserialize(value, attr, data, **kwargs)
        if result is not None:
            result = sanitize_text_field(result)
        return result


def create_sanitized_string_field(**kwargs: Any) -> SanitizedStrField:
    """Create a SanitizedStrField with given keyword arguments.

    Args:
        **kwargs: Keyword arguments to pass to the field constructor.

    Returns:
        A configured SanitizedStrField instance.
    """
    return SanitizedStrField(**kwargs)
