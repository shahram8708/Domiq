"""CLI script to create an admin user for DOMIQ platform."""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import click
from dotenv import load_dotenv


@click.group()
def cli():
    """DOMIQ admin management CLI."""


@cli.command()
@click.option("--email", prompt=True, help="Admin email address")
@click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True, help="Admin password")
@click.option("--full_name", default="Platform Administrator", help="Admin full name")
def create_admin(email: str, password: str, full_name: str) -> None:
    """Create a new admin user account.

    Args:
        email: The admin's email address.
        password: The admin's password.
        full_name: The admin's full name.
    """
    load_dotenv()

    flask_env = os.environ.get("FLASK_ENV", "development")
    from app import create_app
    app = create_app(flask_env)

    with app.app_context():
        from datetime import datetime
        import bcrypt
        from app.extensions import db
        from app.models.user import User, UserRole
        from app.repositories.user_repository import UserRepository

        repo = UserRepository()
        existing = repo.get_by_email(email)
        if existing:
            click.echo(f"Error: A user with email '{email}' already exists.", err=True)
            sys.exit(1)

        try:
            rounds = int(app.config.get("BCRYPT_ROUNDS", 12))
            salt = bcrypt.gensalt(rounds=rounds)
            pwd_hash = bcrypt.hashpw(password.encode(), salt).decode()

            user = User(
                email=email.lower().strip(),
                password_hash=pwd_hash,
                full_name=full_name,
                role=UserRole.admin.value,
                email_verified=True,
                is_active=True,
                privacy_policy_accepted_at=datetime.utcnow(),
            )
            db.session.add(user)
            db.session.commit()
            click.echo(f"Admin user created successfully: {email}")
        except Exception as exc:
            click.echo(f"Error creating admin user: {exc}", err=True)
            sys.exit(1)


if __name__ == "__main__":
    cli()
