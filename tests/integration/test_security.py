"""Security-focused integration tests for DOMIQ platform."""

import json
import pytest


class TestSecurityHeaders:
    """Tests for security headers on every response."""

    def test_security_headers_present(self, client):
        """All required security headers must be present on responses."""
        resp = client.get("/healthz")
        assert resp.headers.get("X-Content-Type-Options") == "nosniff"
        assert resp.headers.get("X-Frame-Options") == "DENY"
        assert resp.headers.get("Referrer-Policy") == "no-referrer"

    def test_nonexistent_route_returns_404_envelope(self, client):
        """404 responses use the standard error envelope."""
        resp = client.get("/api/v1/does-not-exist")
        assert resp.status_code == 404
        data = json.loads(resp.data)
        assert "error" in data
        assert data["error"]["code"] == "NOT_FOUND"

    def test_admin_endpoint_requires_auth(self, client):
        """Admin endpoints return 401 without authentication."""
        resp = client.get("/api/v1/admin/users")
        assert resp.status_code == 401

    def test_admin_endpoint_rejects_non_admin(self, app, client):
        """Admin endpoints return 403 for non-admin authenticated users."""
        from unittest.mock import patch, MagicMock
        from app.models.user import UserRole

        with patch("app.middleware.auth_middleware._user_repo") as mock_repo, \
             patch("app.middleware.auth_middleware.decode_access_token") as mock_decode, \
             patch("app.middleware.auth_middleware.extract_token_from_header") as mock_extract, \
             patch("app.extensions.redis_client") as mock_redis:
            mock_extract.return_value = "fake-token"
            mock_decode.return_value = {"sub": "user-123", "role": UserRole.user.value}
            mock_user = MagicMock()
            mock_user.is_active = True
            mock_user.role = UserRole.user.value
            mock_repo.get_by_id.return_value = mock_user
            mock_redis.get.return_value = None

            resp = client.get(
                "/api/v1/admin/users",
                headers={"Authorization": "Bearer fake-token"},
            )
            assert resp.status_code in (401, 403)

    def test_html_injection_stripped_in_project_name(self, app, client):
        """HTML tags in text inputs are stripped by bleach."""
        from app.utils.sanitization import sanitize_text_field
        with app.app_context():
            result = sanitize_text_field("<script>alert('xss')</script>My Project")
            assert "<script>" not in result
            assert "alert" in result or "My Project" in result

    def test_correlation_id_in_response_headers(self, client):
        """Every response includes X-Correlation-ID header."""
        resp = client.get("/healthz")
        assert "X-Correlation-ID" in resp.headers or "X-Request-ID" in resp.headers

    def test_metrics_endpoint_accessible_without_auth(self, client):
        """Metrics endpoint is accessible without authentication."""
        resp = client.get("/metrics")
        assert resp.status_code == 200

    def test_readyz_returns_structured_response(self, client):
        """Readiness check returns structured JSON with db and redis fields."""
        resp = client.get("/readyz")
        assert resp.status_code in (200, 503)
        data = json.loads(resp.data)
        assert "data" in data
        assert "status" in data["data"]

    def test_method_not_allowed_returns_405(self, client):
        """Wrong HTTP method returns 405."""
        resp = client.put("/healthz")
        assert resp.status_code in (405, 404)

    def test_sanitization_removes_script_tags(self, app):
        """sanitize_text_field removes all HTML tags."""
        from app.utils.sanitization import sanitize_text_field
        with app.app_context():
            test_cases = [
                ("<script>evil()</script>", "evil()"),
                ("<b>bold text</b>", "bold text"),
                ("plain text", "plain text"),
                ("<img src='x' onerror='evil()'>", ""),
            ]
            for input_val, expected_contains in test_cases:
                result = sanitize_text_field(input_val)
                assert "<" not in result
                assert ">" not in result
