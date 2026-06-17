"""Local development entry point for DOMIQ platform.

Run with: python run.py

This script automatically runs database migrations and seeds on first startup.
No manual setup is required.
"""

from dotenv import load_dotenv

load_dotenv()

from app import create_app

app = create_app("development")

with app.app_context():
    from app.extensions import db

    try:
        from flask_migrate import upgrade
        upgrade()
    except Exception as exc:
        app.logger.warning(f"Migration warning (tables may already exist): {exc}")

    try:
        from app.models import PackageTier
        tier_count = PackageTier.query.count()
        if tier_count == 0:
            from scripts.seed import run_seed
            run_seed(app)
        else:
            app.logger.info("Database already seeded, skipping seed.")
    except Exception as exc:
        app.logger.warning(f"Seed check warning: {exc}")

    app.logger.info("DOMIQ development server starting on http://0.0.0.0:5000")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True, use_reloader=False)
