"""Mobile device sessions: short-lived access tokens plus rotating refresh tokens.

Tokens are opaque random strings. The database keeps only their SHA-256 digests, so a
database leak does not reveal usable tokens. Every session is bound to the user's
password hash, so a password change or reset signs out every device.
"""

import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from apps.audit.services import record_event

from .models import MobileSession

ACCESS_PREFIX = "fna_"
REFRESH_PREFIX = "fnr_"
MAX_ACTIVE_SESSIONS = 10


def _setting(name, default):
    return getattr(settings, name, default)


def access_ttl():
    return timedelta(seconds=_setting("API_ACCESS_TOKEN_SECONDS", 900))


def refresh_ttl():
    return timedelta(seconds=_setting("API_REFRESH_TOKEN_SECONDS", 30 * 24 * 3600))


def session_ttl():
    return timedelta(seconds=_setting("API_SESSION_MAX_SECONDS", 90 * 24 * 3600))


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _new_token(prefix):
    return prefix + secrets.token_urlsafe(32)


def _token_pair(session, now):
    access = _new_token(ACCESS_PREFIX)
    refresh = _new_token(REFRESH_PREFIX)
    session.access_token_hash = digest(access)
    session.access_expires_at = now + access_ttl()
    session.refresh_token_hash = digest(refresh)
    session.refresh_expires_at = min(now + refresh_ttl(), session.expires_at)
    return {
        "access_token": access,
        "access_expires_at": session.access_expires_at.isoformat(),
        "refresh_token": refresh,
        "refresh_expires_at": session.refresh_expires_at.isoformat(),
        "token_type": "Bearer",
        "session_id": str(session.pk),
    }


def _clean_device_name(value):
    text = " ".join(str(value or "").split())
    return "".join(char for char in text if char.isprintable())[:80]


@transaction.atomic
def create_session(*, user, device_name="", platform=""):
    now = timezone.now()
    if platform not in MobileSession.Platform.values:
        platform = MobileSession.Platform.OTHER
    # Keep the newest sessions only, so a leaked password cannot pile up devices.
    active = MobileSession.objects.select_for_update().filter(user=user, revoked_at__isnull=True).order_by("-created_at")
    for stale in active[MAX_ACTIVE_SESSIONS - 1:]:
        stale.revoked_at = now
        stale.revoke_reason = "session_limit"
        stale.save(update_fields=("revoked_at", "revoke_reason"))
    session = MobileSession(
        user=user,
        device_name=_clean_device_name(device_name),
        platform=platform,
        auth_hash=user.get_session_auth_hash(),
        expires_at=now + session_ttl(),
        last_used_at=now,
    )
    tokens = _token_pair(session, now)
    session.save()
    record_event(actor=user, action="api.session_created", obj=session, outcome="SUCCESS", metadata={"platform": platform})
    return session, tokens


def _is_live(session, user, now):
    return (
        session.revoked_at is None
        and session.expires_at > now
        and user.is_active
        and constant_time_compare(session.auth_hash, user.get_session_auth_hash())
    )


def authenticate_access_token(token):
    """Return (user, session) for a valid access token, or None."""
    if not isinstance(token, str) or not token.startswith(ACCESS_PREFIX) or len(token) > 100:
        return None
    session = (
        MobileSession.objects.select_related("user")
        .filter(access_token_hash=digest(token))
        .first()
    )
    now = timezone.now()
    if session is None or session.access_expires_at <= now or not _is_live(session, session.user, now):
        return None
    if session.last_used_at is None or session.last_used_at < now - timedelta(minutes=1):
        MobileSession.objects.filter(pk=session.pk).update(last_used_at=now)
    return session.user, session


class RefreshRejected(Exception):
    pass


def rotate_refresh_token(token):
    """Exchange a refresh token for a new pair. Reusing an old token revokes the session."""
    if not isinstance(token, str) or not token.startswith(REFRESH_PREFIX) or len(token) > 100:
        raise RefreshRejected()
    result = _rotate(digest(token))
    if result is None:
        raise RefreshRejected()
    return result


@transaction.atomic
def _rotate(hashed):
    # Returns None instead of raising, so a reuse revocation is committed, not rolled back.
    now = timezone.now()
    session = MobileSession.objects.select_for_update().filter(refresh_token_hash=hashed).first()
    if session is None:
        reused = MobileSession.objects.select_for_update().filter(previous_refresh_hash=hashed, revoked_at__isnull=True).first()
        if reused is not None:
            reused.revoked_at = now
            reused.revoke_reason = "refresh_reuse"
            reused.save(update_fields=("revoked_at", "revoke_reason"))
            record_event(actor=reused.user, action="api.refresh_reuse", obj=reused, outcome="REVOKED", reason_code="refresh_reuse")
        return None
    user = get_user_model().objects.get(pk=session.user_id)
    if session.refresh_expires_at <= now or not _is_live(session, user, now):
        return None
    session.previous_refresh_hash = hashed
    session.last_used_at = now
    tokens = _token_pair(session, now)
    session.save(update_fields=(
        "previous_refresh_hash", "last_used_at", "access_token_hash", "access_expires_at",
        "refresh_token_hash", "refresh_expires_at",
    ))
    return session, tokens


def revoke_session(session, *, reason, actor=None):
    if session.revoked_at is not None:
        return False
    session.revoked_at = timezone.now()
    session.revoke_reason = reason[:40]
    session.save(update_fields=("revoked_at", "revoke_reason"))
    record_event(actor=actor or session.user, action="api.session_revoked", obj=session, outcome="REVOKED", reason_code=reason[:80])
    return True


def revoke_all_sessions(user, *, reason):
    sessions = list(MobileSession.objects.filter(user=user, revoked_at__isnull=True))
    for session in sessions:
        revoke_session(session, reason=reason, actor=user)
    return len(sessions)
