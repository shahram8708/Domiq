"""Production Gunicorn WSGI entry point for DOMIQ platform.

Run with:
    gunicorn wsgi:application --workers=9 --worker-class=gevent --timeout=30 --bind=0.0.0.0:8000

DOMIQ runs behind an AWS ALB or nginx reverse proxy that handles SSL termination.
HTTP to HTTPS redirection is configured at the load balancer level.
Alembic migrations run automatically on each Gunicorn startup and are idempotent.
"""

from dotenv import load_dotenv

load_dotenv()

from app import create_app

application = create_app("production")

with application.app_context():
    try:
        from flask_migrate import upgrade
        upgrade()
    except Exception as exc:
        application.logger.critical(f"Migration failed on startup: {exc}")

    try:
        from app.models import User
        admin_count = User.query.filter_by(role="admin").count()
        if admin_count == 0:
            application.logger.critical(
                "No admin user exists. Run scripts/seed.py to create the initial admin."
            )
        else:
            application.logger.info("DOMIQ production application initialized successfully.")
    except Exception as exc:
        application.logger.warning(f"Admin check warning: {exc}")
