import logging
import smtplib

from django.contrib.auth import authenticate
from django.contrib.auth.forms import PasswordResetForm
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404

from apps.accounts.forms import RegistrationForm
from apps.accounts.views import _send_verification

from ..http import ApiError, api_view, form_data, form_errors, iso, json_response, parse_json
from ..models import MobileSession
from ..serializers import serialize_user
from ..tokens import RefreshRejected, create_session, revoke_session, rotate_refresh_token

logger = logging.getLogger(__name__)


def _session_payload(user, tokens):
    return {"tokens": tokens, "user": serialize_user(user)}


@api_view(["POST"], auth=False)
def login(request):
    data = parse_json(request)
    email = str(data.get("email") or "").strip()[:254]
    password = data.get("password")
    if not email or not isinstance(password, str) or not password:
        raise ApiError(400, "validation_error", "Enter your email and password.")
    user = authenticate(request, username=email, password=password)
    if user is None or not user.is_active:
        raise ApiError(401, "invalid_credentials", "Email or password is incorrect.")
    _, tokens = create_session(user=user, device_name=data.get("device_name", ""), platform=str(data.get("platform", "")))
    return json_response(_session_payload(user, tokens), status=200)


@api_view(["POST"], auth=False)
def register(request):
    data = parse_json(request)
    fields = form_data(data, ("name", "email", "password", "password_confirm"))
    form = RegistrationForm({
        "name": fields.get("name", ""),
        "email": fields.get("email", ""),
        "password1": fields.get("password", ""),
        "password2": fields.get("password_confirm", ""),
    })
    if not form.is_valid():
        error = form_errors(form)
        # Keep the API's field names, not the web form's.
        renamed = {"password1": "password", "password2": "password_confirm"}
        error.fields = {renamed.get(key, key): value for key, value in error.fields.items()}
        raise error
    try:
        with transaction.atomic():
            user = form.save()
    except IntegrityError as exc:
        raise ApiError(400, "validation_error", "Check the highlighted fields.", {"email": ["An account with this email already exists."]}) from exc
    email_sent = True
    try:
        _send_verification(request, user)
    except (OSError, smtplib.SMTPException):
        logger.error("Registration verification email could not be delivered")
        email_sent = False
    _, tokens = create_session(user=user, device_name=data.get("device_name", ""), platform=str(data.get("platform", "")))
    payload = _session_payload(user, tokens)
    payload["verification_email_sent"] = email_sent
    return json_response(payload, status=201)


@api_view(["POST"], auth=False)
def refresh(request):
    data = parse_json(request)
    try:
        session, tokens = rotate_refresh_token(data.get("refresh_token"))
    except RefreshRejected as exc:
        raise ApiError(401, "invalid_refresh_token", "Your session ended. Sign in again.") from exc
    return json_response({"tokens": tokens, "user": serialize_user(session.user)})


@api_view(["POST"])
def logout(request):
    revoke_session(request.api_session, reason="logout")
    return json_response({"revoked": True})


@api_view(["POST"], auth=False)
def password_reset(request):
    data = parse_json(request)
    form = PasswordResetForm(form_data(data, ("email",)))
    if form.is_valid():
        try:
            form.save(
                request=request,
                use_https=request.is_secure(),
                email_template_name="accounts/password_reset_email.txt",
            )
        except (OSError, smtplib.SMTPException):
            logger.error("Password reset email could not be delivered")
    # Same answer whether or not the account exists, so emails cannot be enumerated.
    return json_response({"detail": "If an account uses that email, a reset link is on its way."}, status=202)


@api_view(["POST"])
def resend_verification(request):
    if request.user.is_verified:
        return json_response({"sent": False, "already_verified": True})
    try:
        _send_verification(request, request.user)
    except (OSError, smtplib.SMTPException) as exc:
        raise ApiError(503, "email_unavailable", "We couldn't send the verification email. Please try again shortly.") from exc
    return json_response({"sent": True, "already_verified": False})


def _serialize_session(session, current):
    return {
        "id": str(session.pk),
        "device_name": session.device_name,
        "platform": session.platform,
        "created_at": iso(session.created_at),
        "last_used_at": iso(session.last_used_at),
        "current": session.pk == current.pk,
    }


@api_view(["GET"])
def sessions(request):
    items = MobileSession.objects.filter(user=request.user, revoked_at__isnull=True).order_by("-last_used_at", "-created_at")
    return json_response({"results": [_serialize_session(item, request.api_session) for item in items]})


@api_view(["DELETE", "POST"])
def session_revoke(request, session_id):
    session = get_object_or_404(MobileSession, pk=session_id, user=request.user, revoked_at__isnull=True)
    revoke_session(session, reason="user_revoked")
    return json_response({"revoked": True})
