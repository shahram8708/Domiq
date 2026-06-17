"""Pytest configuration and shared fixtures for DOMIQ tests."""

import pytest
from unittest.mock import MagicMock


@pytest.fixture(scope="session")
def app():
    """Create Flask application for testing."""
    import os
    os.environ.setdefault("SECRET_KEY", "test-secret-key-for-testing-only")
    os.environ.setdefault("JWT_PRIVATE_KEY", "")
    os.environ.setdefault("JWT_PUBLIC_KEY", "")
    os.environ.setdefault("ADMIN_EMAIL", "admin@test.com")
    os.environ.setdefault("ADMIN_PASSWORD", "TestPass@123")

    from app import create_app
    flask_app = create_app("testing")

    with flask_app.app_context():
        from app.extensions import db
        db.create_all()
        yield flask_app
        db.drop_all()


@pytest.fixture(scope="function")
def client(app):
    """Create a Flask test client."""
    return app.test_client()


@pytest.fixture(scope="function")
def db_session(app):
    """Provide a clean database session for each test."""
    from app.extensions import db

    with app.app_context():
        connection = db.engine.connect()
        transaction = connection.begin()

        yield db.session

        db.session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture(scope="function")
def redis_client():
    """Provide a mock Redis client for testing."""
    mock_redis = MagicMock()
    mock_redis.get.return_value = None
    mock_redis.set.return_value = True
    mock_redis.delete.return_value = 1
    mock_redis.incr.return_value = 1
    mock_redis.expire.return_value = True
    mock_redis.ping.return_value = True
    mock_redis.scan_iter.return_value = iter([])
    mock_redis.llen.return_value = 0
    mock_redis.decr.return_value = 0
    return mock_redis


@pytest.fixture(scope="function")
def admin_user(app, db_session):
    """Create a test admin user."""
    from datetime import datetime
    from app.models.user import User, UserRole
    from app.extensions import db

    with app.app_context():
        import bcrypt
        salt = bcrypt.gensalt(rounds=4)
        pwd_hash = bcrypt.hashpw(b"AdminPass@1234", salt).decode()
        user = User(
            email="admin@testdomiq.com",
            password_hash=pwd_hash,
            full_name="Test Admin",
            role=UserRole.admin.value,
            email_verified=True,
            is_active=True,
            privacy_policy_accepted_at=datetime.utcnow(),
        )
        db.session.add(user)
        db.session.commit()
        yield user
        db.session.delete(user)
        db.session.commit()


@pytest.fixture(scope="function")
def regular_user(app, db_session):
    """Create a test regular user."""
    from datetime import datetime
    from app.models.user import User, UserRole
    from app.extensions import db

    with app.app_context():
        import bcrypt
        salt = bcrypt.gensalt(rounds=4)
        pwd_hash = bcrypt.hashpw(b"UserPass@1234", salt).decode()
        user = User(
            email="user@testdomiq.com",
            password_hash=pwd_hash,
            full_name="Test User",
            role=UserRole.user.value,
            email_verified=True,
            is_active=True,
            privacy_policy_accepted_at=datetime.utcnow(),
        )
        db.session.add(user)
        db.session.commit()
        yield user
        db.session.delete(user)
        db.session.commit()
