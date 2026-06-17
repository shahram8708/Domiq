"""Business validation utilities for DOMIQ platform."""

import re
from datetime import date
from typing import List, Optional

from app.exceptions import ValidationError


def validate_email_format(email: str) -> None:
    """Validate email address format.

    Args:
        email: The email address to validate.

    Raises:
        ValidationError: If email format is invalid.
    """
    pattern = r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$"
    if not re.match(pattern, email):
        raise ValidationError("Invalid email format.")


def validate_password_strength(password: str) -> None:
    """Validate password meets minimum strength requirements.

    Args:
        password: The plaintext password to validate.

    Raises:
        ValidationError: If password does not meet requirements.
    """
    errors: List[str] = []
    if len(password) < 8:
        errors.append("Password must be at least 8 characters.")
    if not re.search(r"[A-Z]", password):
        errors.append("Password must contain at least one uppercase letter.")
    if not re.search(r"\d", password):
        errors.append("Password must contain at least one digit.")
    if errors:
        raise ValidationError(" ".join(errors))


def validate_future_date(check_date: Optional[date], field_name: str = "Date") -> None:
    """Validate that a date is not in the past.

    Args:
        check_date: The date to validate.
        field_name: Field name for error messages.

    Raises:
        ValidationError: If the date is in the past.
    """
    if check_date and check_date < date.today():
        raise ValidationError(f"{field_name} cannot be in the past.")


def validate_enum_value(value: str, enum_class, field_name: str = "Value") -> None:
    """Validate that a string is a valid enum member value.

    Args:
        value: The string value to check.
        enum_class: The Python Enum class to check against.
        field_name: Field name for error messages.

    Raises:
        ValidationError: If value is not a valid enum member.
    """
    valid_values = [e.value for e in enum_class]
    if value not in valid_values:
        raise ValidationError(f"{field_name} must be one of: {valid_values}")
