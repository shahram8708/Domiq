#!/usr/bin/env python3
"""Utility script to mark a user's email as verified by ID.

Usage:
    python scripts/verify_email.py <user_id>
"""

import os
import sys
from datetime import datetime

# Ensure project root is on sys.path so `import app` works when running this script
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, os.pardir))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app import create_app


def main():
    if len(sys.argv) != 2:
        print("Usage: python scripts/verify_email.py <user_id>")
        sys.exit(2)
    user_id = sys.argv[1]

    app = create_app("development")
    with app.app_context():
        from app.extensions import db, redis_client
        from app.models.user import User

        user = User.query.get(user_id)
        if not user:
            print(f"User not found: {user_id}")
            sys.exit(1)
        if user.email_verified:
            print(f"User already verified: {user_id}")
            sys.exit(0)

        user.email_verified = True
        user.updated_at = datetime.utcnow()
        try:
            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            print(f"Failed to commit DB change: {exc}")
            sys.exit(1)

        try:
            redis_client.delete(f"email_verify:{user_id}")
        except Exception:
            pass

        print(f"Email verified for user: {user_id}")


if __name__ == "__main__":
    main()
