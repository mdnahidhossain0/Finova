import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError


pytestmark = pytest.mark.django_db


def test_ensure_superuser_creates_and_updates_from_environment(monkeypatch):
    monkeypatch.setenv("DJANGO_SUPERUSER_EMAIL", "admin@example.com")
    monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", "First-secure-password-9")

    call_command("ensure_superuser")

    user = get_user_model().objects.get(email="admin@example.com")
    assert user.is_staff and user.is_superuser and user.is_verified
    assert user.check_password("First-secure-password-9")

    monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", "Rotated-secure-password-8")
    call_command("ensure_superuser")

    assert get_user_model().objects.filter(email="admin@example.com").count() == 1
    user.refresh_from_db()
    assert user.check_password("Rotated-secure-password-8")


def test_ensure_superuser_skips_when_credentials_are_absent(monkeypatch):
    monkeypatch.delenv("DJANGO_SUPERUSER_EMAIL", raising=False)
    monkeypatch.delenv("DJANGO_SUPERUSER_PASSWORD", raising=False)

    call_command("ensure_superuser")

    assert not get_user_model().objects.filter(is_superuser=True).exists()


def test_ensure_superuser_rejects_partial_credentials(monkeypatch):
    monkeypatch.setenv("DJANGO_SUPERUSER_EMAIL", "admin@example.com")
    monkeypatch.delenv("DJANGO_SUPERUSER_PASSWORD", raising=False)

    with pytest.raises(CommandError):
        call_command("ensure_superuser")
