from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from security.authorization import require_activity_access

from .models import Connection
from .providers import CAPABILITIES, get_spec, is_enabled
from .providers.sandbox import issue_code
from .services import begin_connect, complete_connect, disconnect, redirect_uri, update_permissions


def _error_text(exc):
    return "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)


@login_required
def connect(request, slug):
    try:
        return redirect(begin_connect(request, slug))
    except (ValidationError, PermissionDenied) as exc:
        messages.error(request, _error_text(exc))
        return redirect("assistant:apps")


@login_required
def callback(request, slug):
    try:
        connection = complete_connect(request, slug, request.GET)
    except (ValidationError, PermissionDenied) as exc:
        messages.error(request, _error_text(exc))
        return redirect("assistant:apps")
    messages.success(request, f"{connection.spec.name} is connected. Review what the assistant may do below.")
    return redirect("connectors:detail", connection_id=connection.pk)


@login_required
def detail(request, connection_id):
    connection = get_object_or_404(Connection, pk=connection_id, owner=request.user)
    spec = connection.spec
    if request.method == "POST":
        try:
            update_permissions(connection=connection, actor=request.user, capabilities=request.POST.getlist("capabilities"))
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, _error_text(exc))
        else:
            messages.success(request, "Permissions saved.")
        return redirect("connectors:detail", connection_id=connection.pk)
    capabilities = [
        {"capability": CAPABILITIES[code], "granted": code in connection.granted_capabilities, "available": code in connection.scopes}
        for code in (spec.capabilities if spec else ())
    ]
    return render(request, "connectors/detail.html", {"connection": connection, "spec": spec, "capabilities": capabilities})


@login_required
@require_POST
def disconnect_view(request, connection_id):
    connection = get_object_or_404(Connection, pk=connection_id, owner=request.user)
    disconnect(connection=connection, actor=request.user)
    messages.success(request, f"{connection.spec.name if connection.spec else 'Platform'} disconnected and its saved sign-in deleted.")
    return redirect("assistant:apps")


@login_required
def sandbox_authorize(request):
    """Consent screen of the built-in sandbox provider (stands in for a store's own sign-in page)."""
    source = request.POST if request.method == "POST" else request.GET
    slug = source.get("client_id", "")
    spec = get_spec(slug)
    if spec is None or not spec.sandbox or not is_enabled(spec):
        return HttpResponseBadRequest("Unknown sandbox client.")
    expected_redirect = redirect_uri(request, slug)
    state = source.get("state", "")
    challenge = source.get("code_challenge", "")
    if (
        source.get("redirect_uri") != expected_redirect or source.get("response_type", "code") != "code"
        or source.get("code_challenge_method") != "S256" or not 43 <= len(challenge) <= 128 or not state or len(state) > 200
    ):
        return HttpResponseBadRequest("Invalid authorization request.")
    requested = [code for code in source.get("scope", "").split() if code in spec.capabilities]
    if request.method == "POST":
        try:
            require_activity_access(request.user)
        except PermissionDenied as exc:
            messages.error(request, str(exc))
            return redirect("assistant:apps")
        if request.POST.get("decision") != "allow":
            return redirect(f"{expected_redirect}?{urlencode({'error': 'access_denied', 'state': state})}")
        chosen = [code for code in request.POST.getlist("scopes") if code in requested]
        if not chosen:
            messages.error(request, "Choose at least one permission, or select Deny.")
            return redirect(f"{request.path}?{urlencode({k: source.get(k, '') for k in ('client_id', 'redirect_uri', 'response_type', 'scope', 'state', 'code_challenge', 'code_challenge_method')})}")
        code = issue_code(user=request.user, spec=spec, redirect_uri=expected_redirect, code_challenge=challenge, scopes=chosen)
        return redirect(f"{expected_redirect}?{urlencode({'code': code, 'state': state})}")
    return render(request, "connectors/sandbox_authorize.html", {
        "spec": spec,
        "requested": [CAPABILITIES[code] for code in requested],
        "params": {
            "client_id": slug, "redirect_uri": expected_redirect, "response_type": "code", "scope": " ".join(requested),
            "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
        },
    })
