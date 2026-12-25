import base64
import os
import secrets
import subprocess
import sys

import pytest


# Production settings fall back to these when CACHE_URL is unset. The dev
# container's .env sets them, so they must not leak into these checks.
CACHE_FALLBACK_VARIABLES = ("REDIS_URL", "CELERY_BROKER_URL")


def production_env():
    inherited = {name: value for name, value in os.environ.items() if name not in CACHE_FALLBACK_VARIABLES}
    return {
        **inherited,
        "DJANGO_SETTINGS_MODULE": "config.settings.production",
        "DJANGO_SECRET_KEY": secrets.token_urlsafe(64),
        "DJANGO_ALLOWED_HOSTS": "wallet.example.com",
        "POSTGRES_PASSWORD": "Test-database-credential-9!",
        "KYC_DATA_KEY": base64.b64encode(b"k" * 32).decode(),
        "CACHE_URL": "rediss://cache.example.com:6379/1",
        "EMAIL_HOST": "smtp.example.com",
        "DEFAULT_FROM_EMAIL": "wallet@example.com",
        "ALCHEMY_API_KEY": "alchemy-key-for-settings-check",
        "REOWN_PROJECT_ID": "reown-project-for-settings-check",
        "WEB3_WALLET_ENABLED": "True",
    }


def test_production_defaults_pass_django_deployment_checks():
    result = subprocess.run(
        [sys.executable, "manage.py", "check", "--deploy", "--fail-level", "WARNING"],
        env=production_env(), capture_output=True, text=True, timeout=15,
    )
    assert result.returncode == 0, result.stderr


def test_railway_environment_variables_configure_production_settings():
    environment = production_env()
    for name in (
        "POSTGRES_PASSWORD", "POSTGRES_HOST", "POSTGRES_DB", "POSTGRES_USER",
        "CACHE_URL", "DJANGO_ALLOWED_HOSTS",
    ):
        environment.pop(name, None)
    environment.update({
        "DATABASE_URL": "postgresql://rail_user:rail%40pass@postgres.railway.internal:5432/rail_db",
        "REDIS_URL": "redis://default:redis-pass@redis.railway.internal:6379",
        "RAILWAY_PUBLIC_DOMAIN": "finova.up.railway.app",
        "WEB3_WALLET_ENABLED": "False",
    })
    result = subprocess.run(
        [
            sys.executable, "-c",
            "from django.conf import settings; "
            "print(settings.DATABASES['default']); "
            "print(settings.CACHES['default']['LOCATION']); "
            "print(settings.CELERY_BROKER_URL); "
            "print(settings.ALLOWED_HOSTS); "
            "print(settings.SECURE_REDIRECT_EXEMPT); "
            "print(settings.WEB3_WALLET_ENABLED)",
        ],
        env=environment, capture_output=True, text=True, timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert "'NAME': 'rail_db'" in result.stdout
    assert "'USER': 'rail_user'" in result.stdout
    assert "'PASSWORD': 'rail@pass'" in result.stdout
    assert "redis://default:redis-pass@redis.railway.internal:6379" in result.stdout
    assert "finova.up.railway.app" in result.stdout
    assert "healthcheck.railway.app" in result.stdout
    assert "^health/$" in result.stdout
    assert "False" in result.stdout


@pytest.mark.parametrize("field,value", [
    ("DJANGO_SECRET_KEY", "insecure-placeholder"),
    ("DJANGO_ALLOWED_HOSTS", "*"),
    ("KYC_DATA_KEY", "not-a-key"),
    ("CACHE_URL", ""),
    ("EMAIL_HOST", ""),
    ("ALCHEMY_API_KEY", ""),
    ("REOWN_PROJECT_ID", ""),
])
def test_production_refuses_missing_or_unsafe_configuration(field, value):
    environment = production_env()
    environment[field] = value
    result = subprocess.run(
        [sys.executable, "-c", "import config.settings.production"],
        env=environment, capture_output=True, text=True, timeout=10,
    )
    assert result.returncode != 0
    assert "ImproperlyConfigured" in result.stderr
