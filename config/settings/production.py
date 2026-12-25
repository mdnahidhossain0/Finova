"""Production settings. Required secrets are validated before startup."""

import base64
import binascii
import os

from django.core.exceptions import ImproperlyConfigured
from psycopg import ProgrammingError
from psycopg.conninfo import conninfo_to_dict

from .base import *  # noqa: F401, F403


def required(name):
    value = os.environ.get(name, "").strip()
    if not value or value.lower().startswith(("change-me", "insecure", "replace-")):
        raise ImproperlyConfigured(f"Set a production value for {name}.")
    return value


SECRET_KEY = required("DJANGO_SECRET_KEY")
if len(SECRET_KEY) < 50 or len(set(SECRET_KEY)) < 5:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be a high-entropy secret of at least 50 characters.")

allowed_hosts = os.environ.get("DJANGO_ALLOWED_HOSTS", "").strip()
if not allowed_hosts:
    allowed_hosts = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "").strip()
if not allowed_hosts:
    raise ImproperlyConfigured("Set a production value for DJANGO_ALLOWED_HOSTS.")
ALLOWED_HOSTS = allowed_hosts.split(",")
ALLOWED_HOSTS = [host.strip() for host in ALLOWED_HOSTS]
if "*" in ALLOWED_HOSTS or any(not host for host in ALLOWED_HOSTS):
    raise ImproperlyConfigured("Configure explicit production hostnames.")
if os.environ.get("RAILWAY_PUBLIC_DOMAIN"):
    ALLOWED_HOSTS.append("healthcheck.railway.app")

database_url = os.environ.get("DATABASE_URL", "").strip()
if database_url:
    try:
        database_config = conninfo_to_dict(database_url)
    except ProgrammingError as exc:
        raise ImproperlyConfigured("DATABASE_URL must be a valid PostgreSQL connection URL.") from exc
    if not all(database_config.get(key) for key in ("dbname", "user", "password", "host")):
        raise ImproperlyConfigured("DATABASE_URL must include a database, user, password, and host.")
    DATABASES["default"].update(  # noqa: F405
        NAME=database_config["dbname"],
        USER=database_config["user"],
        PASSWORD=database_config["password"],
        HOST=database_config["host"],
        PORT=database_config.get("port", "5432"),
    )
    database_sslmode = os.environ.get("POSTGRES_SSLMODE") or database_config.get("sslmode") or "require"
else:
    DATABASES["default"]["PASSWORD"] = required("POSTGRES_PASSWORD")  # noqa: F405
    database_sslmode = os.environ.get("POSTGRES_SSLMODE") or "require"
DATABASES["default"]["OPTIONS"]["sslmode"] = database_sslmode  # noqa: F405
DATABASES["default"]["OPTIONS"]["options"] = "-c statement_timeout=30000 -c lock_timeout=10000"  # noqa: F405
KYC_ENFORCEMENT_ENABLED = True
# Sandbox stores are for development and demos; opt in explicitly in production.
CONNECTORS_SANDBOX_ENABLED = os.environ.get("CONNECTORS_SANDBOX_ENABLED", "False").lower() == "true"
KYC_DATA_KEY = required("KYC_DATA_KEY")
try:
    if len(base64.b64decode(KYC_DATA_KEY, validate=True)) != 32:
        raise ValueError
except (ValueError, binascii.Error) as exc:
    raise ImproperlyConfigured("KYC_DATA_KEY must encode 32 random bytes.") from exc

WEB3_WALLET_ENABLED = os.environ.get("WEB3_WALLET_ENABLED", "False").lower() == "true"
if WEB3_WALLET_ENABLED:  # noqa: F405
    ALCHEMY_API_KEY = required("ALCHEMY_API_KEY")
    REOWN_PROJECT_ID = required("REOWN_PROJECT_ID")

cache_url = os.environ.get("CACHE_URL") or os.environ.get("REDIS_URL")
if not cache_url:
    raise ImproperlyConfigured("Set CACHE_URL or REDIS_URL.")
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": cache_url,
        "TIMEOUT": 300,
        "OPTIONS": {"socket_connect_timeout": 3, "socket_timeout": 3},
    }
}
CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL") or os.environ.get("REDIS_URL") or cache_url
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = required("EMAIL_HOST")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = True
DEFAULT_FROM_EMAIL = required("DEFAULT_FROM_EMAIL")
SERVER_EMAIL = DEFAULT_FROM_EMAIL

MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")  # noqa: F405
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_NAME = "__Host-agentwallet-session"
CSRF_COOKIE_NAME = "__Host-agentwallet-csrf"
SESSION_COOKIE_AGE = 3600
DEBUG = False
SECURE_REDIRECT_EXEMPT = [r"^health/$"]

CELERY_TASK_SOFT_TIME_LIMIT = 120
CELERY_TASK_TIME_LIMIT = 150
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {"gunicorn.error": {"handlers": ["console"], "level": "INFO", "propagate": False}},
}
