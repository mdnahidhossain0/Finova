"""Shared, atomic attempt counters; no raw email or IP is stored in cache keys."""

import ipaddress
import json
import logging
import math
import time

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import RequestDataTooBig
from django.http import JsonResponse
from django.shortcuts import render
from django.utils.crypto import salted_hmac

logger = logging.getLogger(__name__)


def consume_limit(scope, identity, *, limit, window):
    bucket = int(time.time() // window)
    digest = salted_hmac("rate-limit", str(identity)).hexdigest()
    key = f"rate:{scope}:{digest}:{bucket}"
    if cache.add(key, 1, timeout=window + 1):
        count = 1
    else:
        try:
            count = cache.incr(key)
        except ValueError:
            # The previous bucket expired between add() and incr().
            return consume_limit(scope, identity, limit=limit, window=window)
    retry_after = max(1, math.ceil(window - (time.time() % window)))
    return count <= limit, retry_after


def _json_email(request):
    """Email from a JSON login body, for per-identity limits. Never raises."""
    try:
        data = json.loads(request.body or b"{}")
    except (ValueError, UnicodeDecodeError, RequestDataTooBig):
        return ""
    value = data.get("email", "") if isinstance(data, dict) else ""
    return value.strip().casefold()[:254] if isinstance(value, str) else ""


# Mobile API endpoints that move money or end the account.
API_SENSITIVE_PATHS = ("/api/v1/transfers/confirm/", "/api/v1/custody/withdrawals/confirm/", "/api/v1/me/delete/")
# Task funding reserves money and release pays it out; both check the password.
API_SENSITIVE_SUFFIXES = ("/fund/", "/release/")


def client_ip(request):
    address = request.META.get("REMOTE_ADDR", "unknown")
    if address in settings.TRUSTED_PROXY_IPS:
        forwarded = request.META.get("HTTP_X_REAL_IP", "")
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError:
            pass
    return address


def error_response(request, *, status, title, message, retry_after=None):
    context = {"title": title, "message": message, "retry_after": retry_after}
    if request.path.startswith("/api/"):
        code = "rate_limited" if status == 429 else "temporarily_unavailable"
        response = JsonResponse({"error": {"code": code, "message": message}, "retry_after": retry_after}, status=status)
    elif "application/json" in request.headers.get("Accept", ""):
        response = JsonResponse(context, status=status)
    else:
        response = render(request, "errors/status.html", context, status=status)
    if retry_after:
        response["Retry-After"] = str(retry_after)
    response["Cache-Control"] = "no-store"
    return response


class RateLimitMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not settings.RATE_LIMIT_ENABLED or request.method in ("GET", "HEAD", "OPTIONS"):
            return self.get_response(request)
        address = client_ip(request)
        rules = []
        if request.path in ("/accounts/login/", "/admin/login/"):
            rules.append(("login-ip", address, 30, 300))
            username = request.POST.get("username", "").strip().casefold()[:254]
            rules.append(("login-identity", username, 10, 300))
        elif request.path == "/accounts/register/":
            rules.append(("register", address, 5, 3600))
        elif request.path == "/accounts/password-reset/":
            rules.append(("password-reset", address, 5, 3600))
        elif request.path == "/accounts/verify/send/":
            rules.append(("verify-email", str(request.user.pk), 3, 3600))
        elif request.path == "/api/v1/auth/login/":
            rules.append(("login-ip", address, 30, 300))
            rules.append(("login-identity", _json_email(request), 10, 300))
        elif request.path == "/api/v1/auth/register/":
            rules.append(("register", address, 5, 3600))
        elif request.path == "/api/v1/auth/password-reset/":
            rules.append(("password-reset", address, 5, 3600))
        elif request.path == "/api/v1/auth/refresh/":
            rules.append(("api-refresh", address, 60, 300))
        elif request.path == "/api/v1/auth/verify-email/":
            rules.append(("verify-email", str(request.user.pk), 3, 3600))
        elif request.path == "/webhooks/fireblocks/":
            rules.append(("fireblocks-webhook", address, 600, 60))
        elif request.user.is_authenticated and request.path.startswith("/web3/rpc/"):
            # Balance polling is frequent and read-only; broadcasts are limited again in the view.
            rules.append(("web3-rpc", str(request.user.pk), 240, 60))
        elif request.user.is_authenticated:
            rules.append(("activity", str(request.user.pk), 60, 60))
            if request.path in ("/accounts/kyc/", "/api/v1/kyc/"):
                # Each submission carries photos and a video; a few per hour is plenty.
                rules.append(("kyc-submit", str(request.user.pk), 5, 3600))
            if request.path.startswith(("/assistant/", "/api/v1/assistant/")):
                rules.append(("assistant", str(request.user.pk), 15, 60))
            if (
                request.path in ("/transfers/confirm/", "/send/external/confirm/", "/accounts/delete/")
                or request.path in API_SENSITIVE_PATHS
                or (request.path.startswith("/api/v1/tasks/") and request.path.endswith(API_SENSITIVE_SUFFIXES))
                # Web task funding and release check the password too.
                or (request.path.startswith("/tasks/") and request.path.endswith("/fund/"))
                or (request.path.startswith("/payments/") and request.path.endswith("/release/"))
                or (request.path.startswith(("/money-requests/", "/api/v1/money-requests/")) and request.path.endswith("/accept/"))
            ):
                rules.append(("sensitive", str(request.user.pk), 10, 300))
        try:
            for scope, identity, limit, window in rules:
                allowed, retry_after = consume_limit(scope, identity, limit=limit, window=window)
                if not allowed:
                    return error_response(
                        request, status=429, title="Please slow down",
                        message="Too many attempts. Wait a moment before trying again.", retry_after=retry_after,
                    )
        except Exception:
            logger.error("Rate limiting backend unavailable")
            if settings.RATE_LIMIT_FAIL_CLOSED:
                return error_response(
                    request, status=503, title="Temporarily unavailable",
                    message="This action is temporarily unavailable. Please try again shortly.", retry_after=30,
                )
        return self.get_response(request)
