"""End-to-end integration tests for DOMIQ platform."""

import json
import pytest
from datetime import datetime
from unittest.mock import patch, MagicMock


class TestPlatformFoundation:
    """Tests that verify core platform functionality works end-to-end."""

    def test_health_liveness(self, client):
        """Liveness endpoint always returns 200."""
        resp = client.get("/healthz")
        assert resp.status_code == 200
        data = json.loads(resp.data)
        assert data["data"]["status"] == "ok"

    def test_health_readiness_structure(self, client):
        """Readiness endpoint returns correct structure."""
        resp = client.get("/readyz")
        assert resp.status_code in (200, 503)
        data = json.loads(resp.data)
        assert "data" in data
        payload = data["data"]
        assert "status" in payload
        assert "database" in payload
        assert "redis" in payload

    def test_prometheus_metrics_available(self, client):
        """Prometheus metrics endpoint returns metrics data."""
        resp = client.get("/metrics")
        assert resp.status_code == 200
        content = resp.data.decode("utf-8")
        assert "http_requests_total" in content

    def test_swagger_docs_available(self, client):
        """Swagger UI endpoint is accessible."""
        resp = client.get("/api/v1/docs")
        assert resp.status_code in (200, 301, 302, 308)

    def test_unauthenticated_project_access_denied(self, client):
        """Project endpoints require authentication."""
        resp = client.get("/api/v1/projects/")
        assert resp.status_code == 401

    def test_unauthenticated_admin_access_denied(self, client):
        """Admin endpoints require authentication."""
        resp = client.get("/api/v1/admin/dashboard")
        assert resp.status_code == 401

    def test_catalogue_requires_auth(self, client):
        """Catalogue endpoints require authentication."""
        resp = client.get("/api/v1/packages")
        assert resp.status_code == 401

    def test_response_envelope_structure_success(self, client):
        """Success responses follow the standard envelope format."""
        resp = client.get("/healthz")
        data = json.loads(resp.data)
        assert "data" in data
        assert "meta" in data
        assert "request_id" in data["meta"]
        assert "timestamp" in data["meta"]

    def test_response_envelope_structure_error(self, client):
        """Error responses follow the standard error envelope format."""
        resp = client.get("/api/v1/projects/nonexistent-id-999")
        assert resp.status_code == 401
        data = json.loads(resp.data)
        assert "error" in data
        assert "code" in data["error"]
        assert "message" in data["error"]


class TestSanitizationIntegration:
    """Integration tests for input sanitization."""

    def test_bleach_strips_html(self, app):
        """HTML injection is stripped by bleach sanitization."""
        from app.utils.sanitization import SanitizedStrField
        import marshmallow as ma

        with app.app_context():
            class TestSchema(ma.Schema):
                name = SanitizedStrField()

            schema = TestSchema()
            result = schema.load({"name": "<script>alert('xss')</script>Safe Name"})
            assert "<script>" not in result["name"]
            assert "Safe Name" in result["name"]

    def test_sanitization_preserves_plain_text(self, app):
        """Plain text is preserved through sanitization."""
        from app.utils.sanitization import sanitize_text_field

        with app.app_context():
            plain_text = "Singapore HDB Renovation 2026"
            result = sanitize_text_field(plain_text)
            assert result == plain_text

    def test_crypto_utils_token_hash_verify(self, app):
        """Token hash generation and verification work correctly."""
        from app.utils.crypto_utils import generate_secure_token, hash_token, verify_token_hash

        with app.app_context():
            token = generate_secure_token(32)
            token_hash = hash_token(token)
            assert verify_token_hash(token, token_hash)
            assert not verify_token_hash("wrong-token", token_hash)

    def test_storage_utils_build_file_key(self, app):
        """File key builder produces correct format."""
        from app.utils.storage_utils import build_file_key

        with app.app_context():
            key = build_file_key("room_image", "user-123", "photo.jpg")
            parts = key.split("/")
            assert parts[0] == "room_image"
            assert parts[1] == "user-123"
            assert key.endswith(".jpg")

    def test_pagination_params_clamped(self, app, client):
        """Pagination parameters are clamped to valid ranges."""
        from app.utils.pagination import get_pagination_params

        with app.app_context():
            from flask import Flask
            test_app = Flask(__name__)
            with test_app.test_request_context("/?page=0&per_page=999"):
                params = get_pagination_params(MagicMock(args={"page": "0", "per_page": "999"}))
                assert params.page >= 1
                assert params.per_page <= 100
