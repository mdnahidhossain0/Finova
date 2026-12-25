"""
Django base settings for AgentWallet.

Shared configuration imported by local.py and test.py.
Environment-specific overrides live in those modules.
"""

import json
import os
from pathlib import Path

# Build paths: BASE_DIR is the repository root (parent of config/).
BASE_DIR = Path(__file__).resolve().parent.parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "insecure-placeholder")

DEBUG = False

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",")
    if host.strip()
]
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]

# --------------------------------------------------------------------------
# Application definition
# --------------------------------------------------------------------------

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Project apps (added as each phase delivers them)
    "apps.core",
    "apps.accounts",
    "apps.audit",
    "apps.wallet",
    "apps.money_requests",
    "apps.shopping",
    "apps.agentguard",
    "apps.ai_gateway",
    "apps.assistant",
    "apps.research",
    "apps.budgets",
    "apps.web3",
    "apps.api",
    "apps.fx",
    "apps.connectors",
    "apps.agent",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "security.headers.SecurityHeadersMiddleware",
    "security.request_size.RequestSizeLimitMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.api.middleware.ApiTokenAuthenticationMiddleware",
    "security.rate_limits.RateLimitMiddleware",
    "apps.accounts.middleware.KYCRequiredMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.web3.context_processors.web3",
                "apps.fx.context_processors.fx",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# --------------------------------------------------------------------------
# Database
# --------------------------------------------------------------------------

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "agentwallet"),
        "USER": os.environ.get("POSTGRES_USER", "agentwallet"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
        "HOST": os.environ.get("POSTGRES_HOST", "db"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 600,
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {
            "connect_timeout": 5,
        },
    },
}

# --------------------------------------------------------------------------
# Auth
# --------------------------------------------------------------------------

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --------------------------------------------------------------------------
# Internationalization
# --------------------------------------------------------------------------

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# --------------------------------------------------------------------------
# Static files
# --------------------------------------------------------------------------

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
DATA_UPLOAD_MAX_MEMORY_SIZE = 2_000_000
FILE_UPLOAD_MAX_MEMORY_SIZE = 1_000_000
DATA_UPLOAD_MAX_NUMBER_FIELDS = 100
# Whole-request cap, including file uploads (security/request_size.py).
MAX_REQUEST_BYTES = 64 * 1024 * 1024

# --------------------------------------------------------------------------
# Default primary key type
# --------------------------------------------------------------------------

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --------------------------------------------------------------------------
# Security baseline
# --------------------------------------------------------------------------

SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
CSRF_FAILURE_VIEW = "security.error_views.csrf_failure"
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 43_200
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_BROWSER_XSS_FILTER = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
SECURE_SSL_REDIRECT = os.environ.get("DJANGO_SECURE_SSL_REDIRECT", "True").lower() == "true"
SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_SECURE_HSTS_SECONDS", "31536000"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
if os.environ.get("DJANGO_BEHIND_HTTPS_PROXY", "False").lower() == "true":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# --------------------------------------------------------------------------
# Email (overridden per environment)
# --------------------------------------------------------------------------

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
EMAIL_TIMEOUT = 10
PASSWORD_RESET_TIMEOUT = 3600

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
RATE_LIMIT_ENABLED = True
RATE_LIMIT_FAIL_CLOSED = True
TRUSTED_PROXY_IPS = tuple(filter(None, os.environ.get("TRUSTED_PROXY_IPS", "").split(",")))

AI_CREDENTIAL_ACTIVE_KEY_VERSION = os.environ.get("AI_CREDENTIAL_ACTIVE_KEY_VERSION", "")
_raw_credential_keys = os.environ.get("AI_CREDENTIAL_KEYS", "{}")
try:
    AI_CREDENTIAL_KEYS = json.loads(_raw_credential_keys)
except json.JSONDecodeError:
    AI_CREDENTIAL_KEYS = {AI_CREDENTIAL_ACTIVE_KEY_VERSION: _raw_credential_keys} if AI_CREDENTIAL_ACTIVE_KEY_VERSION else {}
AI_PROVIDER_HOST_ALLOWLIST = {
    host.strip().lower()
    for host in os.environ.get("AI_PROVIDER_HOST_ALLOWLIST", "").split(",")
    if host.strip()
}

KYC_ENFORCEMENT_ENABLED = os.environ.get("KYC_ENFORCEMENT_ENABLED", "True").lower() == "true"
KYC_DATA_KEY = os.environ.get("KYC_DATA_KEY", "")
# Encrypted KYC photos and face videos. Must be a private, persistent volume in production.
KYC_MEDIA_ROOT = Path(os.environ.get("KYC_MEDIA_ROOT", str(BASE_DIR / "media" / "kyc")))
# Automated identity check provider (apps/accounts/kyc_checks.py). Empty means manual review.
KYC_CHECK_PROVIDER = os.environ.get("KYC_CHECK_PROVIDER", "").strip()

CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://redis:6379/0")
CELERY_RESULT_BACKEND = None
CELERY_TASK_IGNORE_RESULT = True
CELERY_TASK_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_BROKER_CONNECTION_TIMEOUT = 3
CELERY_TASK_PUBLISH_RETRY = False

# USDT custody stays off until every Fireblocks setting is present.
FIREBLOCKS_ENABLED = os.environ.get("FIREBLOCKS_ENABLED", "False").lower() == "true"
FIREBLOCKS_BASE_URL = os.environ.get("FIREBLOCKS_BASE_URL", "https://sandbox-api.fireblocks.io/v1")
FIREBLOCKS_JWKS_URL = os.environ.get("FIREBLOCKS_JWKS_URL", "https://sandbox-keys.fireblocks.io/.well-known/jwks.json")
FIREBLOCKS_ALLOW_NON_SANDBOX = os.environ.get("FIREBLOCKS_ALLOW_NON_SANDBOX", "False").lower() == "true"
FIREBLOCKS_API_KEY = os.environ.get("FIREBLOCKS_API_KEY", "")
FIREBLOCKS_SECRET_KEY = os.environ.get("FIREBLOCKS_SECRET_KEY", "").replace("\\n", "\n")
FIREBLOCKS_WORKSPACE_ID = os.environ.get("FIREBLOCKS_WORKSPACE_ID", "")
FIREBLOCKS_TREASURY_VAULT_ID = os.environ.get("FIREBLOCKS_TREASURY_VAULT_ID", "")
FIREBLOCKS_ASSET_IDS = {
    "TON": os.environ.get("FIREBLOCKS_ASSET_TON", ""),
    "POLYGON": os.environ.get("FIREBLOCKS_ASSET_POLYGON", ""),
}
CUSTODY_WITHDRAWAL_FEE_MINOR = int(os.environ.get("CUSTODY_WITHDRAWAL_FEE_MINOR", "10"))
CUSTODY_MIN_WITHDRAWAL_MINOR = int(os.environ.get("CUSTODY_MIN_WITHDRAWAL_MINOR", "100"))
CUSTODY_MIN_DEPOSIT_MINOR = int(os.environ.get("CUSTODY_MIN_DEPOSIT_MINOR", "100"))

# LLM integration is retained but disabled until an administrator enables it.
OLLAMA_ENABLED = os.environ.get("OLLAMA_ENABLED", "False").lower() == "true"
OLLAMA_BASE_URL = "http://ollama:11434"
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:4b")
OLLAMA_TIMEOUT_SECONDS = int(os.environ.get("OLLAMA_TIMEOUT_SECONDS", "180"))
OLLAMA_MAX_PROMPT_CHARS = 12_000
OLLAMA_MAX_OUTPUT_TOKENS = 800
AI_PROVIDER_CONFIG_NAME = os.environ.get("AI_PROVIDER_CONFIG_NAME", "")
AI_TIMEOUT_SECONDS = int(os.environ.get("AI_TIMEOUT_SECONDS", "25"))
AI_MAX_RESPONSE_BYTES = 100_000
AI_MAX_PROMPT_CHARS = 12_000
AI_MAX_OUTPUT_TOKENS = 1200

# Platform connections (apps/connectors). Sandbox stores are fictional and simulate carts and
# orders; real providers stay off until their OAuth client credentials are set.
CONNECTORS_SANDBOX_ENABLED = os.environ.get("CONNECTORS_SANDBOX_ENABLED", "True").lower() == "true"
GOOGLE_OAUTH_CLIENT_ID = os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "").strip()
GOOGLE_OAUTH_CLIENT_SECRET = os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET", "").strip()
# Public origin used in OAuth redirect URIs, e.g. https://app.example.com. Empty = the request host.
CONNECTORS_REDIRECT_BASE = os.environ.get("CONNECTORS_REDIRECT_BASE", "").strip()
CONNECTORS_TIMEOUT_SECONDS = int(os.environ.get("CONNECTORS_TIMEOUT_SECONDS", "10"))
# Commerce agent (apps/agent): approval requests expire after this many minutes.
AGENT_APPROVAL_TTL_MINUTES = int(os.environ.get("AGENT_APPROVAL_TTL_MINUTES", "30"))

RESEARCH_SEARCH_PROVIDER = os.environ.get("RESEARCH_SEARCH_PROVIDER", "TAVILY")
TAVILY_API_KEY = os.environ.get("TAVILY_API_KEY", "")
SEARXNG_BASE_URL = os.environ.get("SEARXNG_BASE_URL", "")
BRAVE_SEARCH_API_KEY = os.environ.get("BRAVE_SEARCH_API_KEY", "")
RESEARCH_TIMEOUT_SECONDS = int(os.environ.get("RESEARCH_TIMEOUT_SECONDS", "10"))
RESEARCH_MAX_BYTES = 1_000_000

# Non-custodial Web3 wallet. Keys never reach the server; these settings only
# configure the read/broadcast relay and the WalletConnect project.
WEB3_WALLET_ENABLED = os.environ.get("WEB3_WALLET_ENABLED", "True").lower() == "true"
WEB3_TESTNETS_ENABLED = os.environ.get("WEB3_TESTNETS_ENABLED", "True").lower() == "true"
ALCHEMY_API_KEY = os.environ.get("ALCHEMY_API_KEY", "").strip()
REOWN_PROJECT_ID = os.environ.get("REOWN_PROJECT_ID", "").strip()
WEB3_RPC_TIMEOUT_SECONDS = int(os.environ.get("WEB3_RPC_TIMEOUT_SECONDS", "10"))

# Mobile API (apps/api). Access tokens are short-lived; refresh tokens rotate on use.
API_ACCESS_TOKEN_SECONDS = int(os.environ.get("API_ACCESS_TOKEN_SECONDS", "900"))
API_REFRESH_TOKEN_SECONDS = int(os.environ.get("API_REFRESH_TOKEN_SECONDS", str(30 * 24 * 3600)))
API_SESSION_MAX_SECONDS = int(os.environ.get("API_SESSION_MAX_SECONDS", str(90 * 24 * 3600)))
# Oldest app version the API still serves; older apps are asked to update.
API_MIN_APP_VERSION = os.environ.get("API_MIN_APP_VERSION", "1.0.0")

# Exchange rates for local-currency estimates (apps/fx), from ExchangeRate-API.
# Without a key the free open-access endpoint is used, which requires the on-page attribution.
EXCHANGERATE_API_KEY = os.environ.get("EXCHANGERATE_API_KEY", "").strip()
FX_AUTO_REFRESH = os.environ.get("FX_AUTO_REFRESH", "True").lower() == "true"
FX_MAX_AGE_HOURS = int(os.environ.get("FX_MAX_AGE_HOURS", "26"))
FX_TIMEOUT_SECONDS = int(os.environ.get("FX_TIMEOUT_SECONDS", "10"))

# --------------------------------------------------------------------------
# Login URLs
# --------------------------------------------------------------------------

LOGIN_URL = "/accounts/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/"
