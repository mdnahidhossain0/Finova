"""Signed, short-lived review drafts for money movements.

The web app keeps a draft in the session for 10 minutes between review and password
confirmation. The API has no session, so the same draft travels as a signed token. The
token is bound to the user and carries the idempotency key, so confirming it twice
returns the same transfer instead of moving money twice.
"""

import uuid
from datetime import timedelta

from django.core import signing
from django.utils import timezone

from .http import ApiError

DRAFT_MAX_AGE_SECONDS = 600


def make_draft(kind, user, payload):
    data = dict(payload, uid=str(user.pk), key=str(uuid.uuid4()))
    token = signing.dumps(data, salt=f"api.draft.{kind}", compress=True)
    expires_at = timezone.now() + timedelta(seconds=DRAFT_MAX_AGE_SECONDS)
    return token, expires_at


def load_draft(kind, user, token):
    if not isinstance(token, str) or not token or len(token) > 2000:
        raise ApiError(400, "draft_required", "Review the details again to continue.")
    try:
        data = signing.loads(token, salt=f"api.draft.{kind}", max_age=DRAFT_MAX_AGE_SECONDS)
    except signing.SignatureExpired as exc:
        raise ApiError(410, "draft_expired", "This review expired after 10 minutes. Start again.") from exc
    except signing.BadSignature as exc:
        raise ApiError(400, "draft_invalid", "This review is not valid. Start again.") from exc
    if not isinstance(data, dict) or data.get("uid") != str(user.pk):
        raise ApiError(400, "draft_invalid", "This review is not valid. Start again.")
    return data


def require_password(user, password):
    if not isinstance(password, str) or not password or not user.check_password(password):
        raise ApiError(403, "invalid_password", "Password is incorrect.")
