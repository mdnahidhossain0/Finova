"""
Local development settings for AgentWallet.

Used inside Docker Compose. Enables debug mode and console email.
"""

import os

from .base import *  # noqa: F401, F403

DEBUG = True

MIDDLEWARE = [
    "security.csrf.LocalCsrfViewMiddleware"
    if middleware == "django.middleware.csrf.CsrfViewMiddleware"
    else middleware
    for middleware in MIDDLEWARE  # noqa: F405
]

ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    if h.strip()
]

# Console email for local verification link testing.
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Relax secure cookie requirements for local HTTP development.
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0
