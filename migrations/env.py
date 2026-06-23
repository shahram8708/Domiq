"""Alembic environment for DOMIQ.

This env.py initializes the Flask app and uses its SQLAlchemy `db` metadata
so Flask-Migrate / Alembic can run migrations from within the app context.
"""

from __future__ import with_statement
import os
import sys
from logging.config import fileConfig

from alembic import context

# add project root to path
basedir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if basedir not in sys.path:
    sys.path.insert(0, basedir)

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Import the Flask app and database
from app import create_app
env = os.getenv("FLASK_ENV", "development")
app = create_app(env)
app.app_context().push()

from app.extensions import db

target_metadata = db.metadata


def run_migrations_offline():
    url = app.config.get("SQLALCHEMY_DATABASE_URI") or config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    connectable = db.engine

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
