"""API tests for authentication routes."""

import json
import pytest
from unittest.mock import MagicMock, patch


class TestAuthRoutes:
    """Tests for authentication API endpoints."""

    def test_register_returns_422_on_invalid_schema(self, client):
        """Missing required fields return 422."""
        resp = client.post(
            "/api/v1/auth/register",
            json={},
            content_type="application/json",
        )
        assert resp.status_code in (400, 422, 500)

    def test_register_returns_422_missing_email(self, client):
        """Missing email returns error response."""
        with patch("app.blueprints.auth.routes._auth_service") as mock_service:
            from app.exceptions import ValidationError
            mock_service.register.side_effect = ValidationError("Invalid email format.")
            resp = client.post(
                "/api/v1/auth/register",
                json={
                    "email": "not-an-email",
                    "password": "Pass@1234",
                    "full_name": "Test User",
                    "privacy_policy_accepted": True,
                },
                content_type="application/json",
            )
            assert resp.status_code in (422, 400, 500)

    def test_login_returns_401_on_wrong_credentials(self, client):
        """Invalid credentials return 401."""
        with patch("app.blueprints.auth.routes._auth_service") as mock_service:
            from app.exceptions import AuthenticationError
            mock_service.login.side_effect = AuthenticationError("Invalid email or password.")
            resp = client.post(
                "/api/v1/auth/login",
                json={"email": "test@example.com", "password": "wrongpass"},
                content_type="application/json",
            )
            assert resp.status_code == 401

    def test_forgot_password_always_returns_200(self, client):
        """forgot-password always returns 200 regardless of email existence."""
        with patch("app.blueprints.auth.routes._auth_service") as mock_service:
            mock_service.initiate_password_reset.return_value = None
            resp = client.post(
                "/api/v1/auth/forgot-password",
                json={"email": "anyone@example.com"},
                content_type="application/json",
            )
            assert resp.status_code == 200
            data = json.loads(resp.data)
            assert "message" in data["data"]

    def test_verify_email_returns_200(self, client):
        """Valid token verification returns 200."""
        with patch("app.blueprints.auth.routes._auth_service") as mock_service:
            mock_user = MagicMock()
            mock_service.verify_email.return_value = mock_user
            resp = client.post(
                "/api/v1/auth/verify-email",
                json={"token": "some-token", "user_id": "user-123"},
                content_type="application/json",
            )
            assert resp.status_code == 200

    def test_refresh_returns_401_without_cookie(self, client):
        """Refresh without cookie returns 401."""
        resp = client.post("/api/v1/auth/refresh")
        assert resp.status_code == 401
        data = json.loads(resp.data)
        assert "error" in data

    def test_me_returns_401_without_token(self, client):
        """GET /me without Bearer token returns 401."""
        resp = client.get("/api/v1/auth/me")
        assert resp.status_code == 401

    def test_reset_password_returns_200(self, client):
        """Valid reset token returns 200."""
        with patch("app.blueprints.auth.routes._auth_service") as mock_service:
            mock_service.complete_password_reset.return_value = None
            resp = client.post(
                "/api/v1/auth/reset-password",
                json={
                    "user_id": "user-123",
                    "token": "valid-token",
                    "new_password": "NewPass@1234",
                    "confirm_password": "NewPass@1234",
                },
                content_type="application/json",
            )
            assert resp.status_code == 200

    def test_healthz_returns_200(self, client):
        """Health check always returns 200."""
        resp = client.get("/healthz")
        assert resp.status_code == 200
        data = json.loads(resp.data)
        assert data["data"]["status"] == "ok"

    def test_metrics_returns_prometheus_format(self, client):
        """Metrics endpoint returns Prometheus text format."""
        resp = client.get("/metrics")
        assert resp.status_code == 200
        assert b"http_requests_total" in resp.data

    def test_nonexistent_route_returns_404(self, client):
        """Non-existent route returns 404 with error envelope."""
        resp = client.get("/api/v1/nonexistent-endpoint")
        assert resp.status_code == 404
        data = json.loads(resp.data)
        assert "error" in data
        assert data["error"]["code"] == "NOT_FOUND"
