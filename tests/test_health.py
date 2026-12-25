"""Health check endpoint tests."""

from unittest.mock import patch
import pytest
from django.test import Client
from django.urls import reverse


@pytest.fixture
def client():
    return Client()


def test_health_check_healthy(client):
    """Health check returns HTTP 200 and connected status when database is reachable."""
    with patch("apps.core.views.connection.cursor"):
        response = client.get(reverse("health_check"))
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["database"] == "connected"


def test_health_check_database_failure(client):
    """Health check returns HTTP 503 and degraded status when database is unreachable."""
    with patch("apps.core.views.connection.cursor", side_effect=Exception("DB connection error")):
        response = client.get(reverse("health_check"))
        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "degraded"
        assert data["database"] == "unavailable"


def test_security_headers_are_applied(client):
    with patch("apps.core.views.connection.cursor"):
        response = client.get(reverse("health_check"))

    assert response.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert response.headers["Permissions-Policy"] == "camera=(), microphone=(), geolocation=(), payment=()"
