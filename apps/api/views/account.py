from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction

from apps.accounts.forms import DeleteAccountForm, IdentityVerificationForm, ProfileForm
from apps.accounts.models import IdentityVerification, Profile
from apps.accounts.services import deactivate_account, locked_verification, submit_identity_verification
from apps.audit.models import AuditEvent

from ..drafts import require_password
from ..http import ApiError, api_view, form_data, json_response, paginate, parse_json, raise_form_errors
from ..serializers import serialize_event, serialize_kyc, serialize_user
from ..tokens import revoke_all_sessions


@api_view(["GET", "PATCH"])
def me(request):
    if request.method == "PATCH":
        profile, _ = Profile.objects.get_or_create(user=request.user)
        data = parse_json(request)
        current = {"display_name": profile.display_name, "country": profile.country, "timezone": profile.timezone}
        updates = form_data({"display_name": data.get("name"), **{key: data.get(key) for key in ("country", "timezone")}}, current.keys())
        form = ProfileForm({**current, **updates}, instance=profile)
        if not form.is_valid():
            raise_form_errors(form)
        form.save()
    return json_response({"user": serialize_user(request.user)})


@api_view(["POST"])
def delete_account(request):
    data = parse_json(request)
    form = DeleteAccountForm(form_data(data, ("password", "confirm")))
    if not form.is_valid():
        raise_form_errors(form)
    require_password(request.user, form.cleaned_data["password"])
    with transaction.atomic():
        revoke_all_sessions(request.user, reason="account_deleted")
        deactivate_account(user=request.user)
    return json_response({"deleted": True})


def _kyc_payload(user):
    return {
        "kyc": serialize_kyc(user),
        "document_types": [{"value": value, "label": label} for value, label in IdentityVerification.DocumentType.choices],
    }


@api_view(["GET", "POST"])
def kyc(request):
    if request.method == "GET":
        return json_response(_kyc_payload(request.user))
    # Photos and the face video travel as multipart/form-data, like the web form.
    if not request.content_type.startswith("multipart/form-data"):
        raise ApiError(415, "unsupported_media_type", "Send identity verification as multipart/form-data with the photos and video.")
    fields = ("legal_name", "date_of_birth", "country_code", "document_type", "document_number", "consent")
    data = {name: request.POST[name] for name in fields if name in request.POST}
    files = {name: request.FILES[name] for name in IdentityVerificationForm.MEDIA_FIELDS if name in request.FILES}
    with transaction.atomic():
        verification = locked_verification(request.user)
        if verification and verification.status in (IdentityVerification.Status.PENDING, IdentityVerification.Status.APPROVED):
            raise ApiError(409, "kyc_already_submitted", "Your identity verification is already submitted.")
        form = IdentityVerificationForm(data, files)
        if not form.is_valid():
            raise_form_errors(form)
        try:
            submit_identity_verification(
                user=request.user, cleaned_data=form.cleaned_data, media_files=form.media_files, media_types=form.media_types,
            )
        except ImproperlyConfigured as exc:
            raise ApiError(503, "kyc_unavailable", "Identity verification is temporarily unavailable. Please try again later.") from exc
    return json_response(_kyc_payload(request.user), status=201)


@api_view(["GET"])
def activity(request):
    events = AuditEvent.objects.filter(actor=request.user).order_by("-created_at")
    return json_response(paginate(request, events, serialize_event, default_size=30))


@api_view(["GET"], auth=False)
def meta(request):
    from apps.wallet.fireblocks import ready_networks

    return json_response({
        "api_version": "1",
        "min_app_version": getattr(settings, "API_MIN_APP_VERSION", "1.0.0"),
        "kyc_enforced": settings.KYC_ENFORCEMENT_ENABLED,
        "custody_networks": ready_networks(),
    })


@api_view(["GET"], auth=False)
def countries(request):
    """Country picker data: code, English name and the currency used for estimates."""
    from apps.fx.services import countries as country_list

    return json_response({"results": country_list()})


@api_view(["GET", "POST", "PATCH", "PUT", "DELETE"], auth=False)
def not_found(request):
    raise ApiError(404, "not_found", "Not found.")
