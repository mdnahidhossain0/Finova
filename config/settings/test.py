"""
Test settings for AgentWallet.

Uses a local PostgreSQL test database with faster password hashing.
"""

from .base import *  # noqa: F401, F403

DEBUG = False
OLLAMA_ENABLED = False
AI_PROVIDER_CONFIG_NAME = ""
TAVILY_API_KEY = ""
BRAVE_SEARCH_API_KEY = ""
SEARXNG_BASE_URL = ""
KYC_ENFORCEMENT_ENABLED = False
RATE_LIMIT_ENABLED = False
FX_AUTO_REFRESH = False
FIREBLOCKS_ENABLED = False
CONNECTORS_SANDBOX_ENABLED = True
GOOGLE_OAUTH_CLIENT_ID = ""
GOOGLE_OAUTH_CLIENT_SECRET = ""
CONNECTORS_REDIRECT_BASE = ""
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0

# Use a faster hasher for test speed.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

# Silence console email noise during tests.
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# Use the same PostgreSQL host but Django creates a test database automatically.
# Override for CI if needed.
