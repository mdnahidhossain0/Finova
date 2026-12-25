"""Connect, use and revoke platform connections.

The OAuth state and PKCE verifier live in the server-side session only. Tokens are encrypted
before they are saved and decrypted only inside `use_connection`, never sent to templates.
"""

import secrets
import time
from contextlib import contextmanager
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.audit.services import record_event
from security.authorization import require_activity_access

from .crypto import ACCESS, REFRESH, open_token, seal_tokens, wipe_tokens
from .models import Connection
from .providers import CAPABILITIES, ProviderAuthError, ProviderError, get_adapter, get_spec, is_enabled
from .providers.sandbox import pkce_challenge

SESSION_KEY = "connector_oauth"
STATE_TTL_SECONDS = 600
MAX_PENDING_STATES = 5


def redirect_uri(request, slug):
    path = reverse("connectors:callback", args=[slug])
    base = getattr(settings, "CONNECTORS_REDIRECT_BASE", "")
    return f"{base.rstrip('/')}{path}" if base else request.build_absolute_uri(path)


def enabled_spec(slug):
    spec = get_spec(slug)
    if not is_enabled(spec):
        raise ValidationError("That platform is not available to connect.")
    return spec


def begin_connect(request, slug):
    """Return the provider's authorization URL and remember state + PKCE verifier in the session."""
    require_activity_access(request.user)
    spec = enabled_spec(slug)
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48)
    now = int(time.time())
    pending = {
        key: value for key, value in (request.session.get(SESSION_KEY) or {}).items()
        if isinstance(value, dict) and now - value.get("t", 0) < STATE_TTL_SECONDS
    }
    pending[state] = {"p": slug, "v": verifier, "t": now}
    request.session[SESSION_KEY] = dict(sorted(pending.items(), key=lambda kv: kv[1]["t"])[-MAX_PENDING_STATES:])
    return get_adapter(spec).authorization_url(
        state=state, code_challenge=pkce_challenge(verifier), redirect_uri=redirect_uri(request, slug),
    )


def _pop_state(request, slug, state):
    pending = dict(request.session.get(SESSION_KEY) or {})
    entry = pending.pop(state, None) if isinstance(state, str) else None
    request.session[SESSION_KEY] = pending
    if not entry or entry.get("p") != slug or int(time.time()) - entry.get("t", 0) >= STATE_TTL_SECONDS:
        raise ValidationError("This connection request expired or did not start here. Start again from Connections.")
    return entry["v"]


def complete_connect(request, slug, params):
    """Handle the OAuth callback: verify state, exchange the code, store encrypted tokens."""
    user = request.user
    require_activity_access(user)
    spec = enabled_spec(slug)
    verifier = _pop_state(request, slug, params.get("state"))
    if params.get("error"):
        record_event(actor=user, action="connector.denied", obj=user, outcome="DENIED", metadata={"provider": slug})
        raise ValidationError(f"{spec.name} was not connected because access was declined.")
    code = params.get("code")
    if not isinstance(code, str) or not code or len(code) > 2048:
        raise ValidationError("The platform did not return an authorization code.")
    try:
        tokens = get_adapter(spec).exchange_code(code=code, code_verifier=verifier, redirect_uri=redirect_uri(request, slug))
    except ProviderError as exc:
        raise ValidationError(str(exc)) from exc
    granted = [code for code in spec.capabilities if code in tokens.scopes]
    with transaction.atomic():
        for previous in Connection.objects.select_for_update().filter(owner=user, provider=slug, status__in=(Connection.Status.ACTIVE, Connection.Status.ERROR)):
            wipe_tokens(previous)
            previous.status = Connection.Status.REVOKED
            previous.revoked_at = timezone.now()
            previous.save()
        connection = Connection(
            owner=user, provider=slug, account_label=tokens.account_label[:120], scopes=list(tokens.scopes),
            granted_capabilities=granted,
            token_expires_at=timezone.now() + timedelta(seconds=tokens.expires_in) if tokens.expires_in else None,
        )
        seal_tokens(connection, access_token=tokens.access_token, refresh_token=tokens.refresh_token)
        connection.save()
        record_event(actor=user, action="connector.connected", obj=connection, outcome="SUCCESS", metadata={"provider": slug})
    return connection


def _owned(connection, actor):
    if connection.owner_id != actor.pk:
        raise PermissionDenied("Only the account owner can change this connection.")


def update_permissions(*, connection, actor, capabilities):
    _owned(connection, actor)
    spec = connection.spec
    if connection.status != Connection.Status.ACTIVE or spec is None:
        raise ValidationError("Reconnect this platform before changing its permissions.")
    requested = [code for code in spec.capabilities if code in set(capabilities)]
    unknown = set(capabilities) - set(spec.capabilities)
    if unknown:
        raise ValidationError("Unknown permission.")
    # The agent can only use what the platform itself granted at sign-in.
    granted = [code for code in requested if code in connection.scopes]
    Connection.objects.filter(pk=connection.pk).update(granted_capabilities=granted, updated_at=timezone.now())
    connection.granted_capabilities = granted
    record_event(actor=actor, action="connector.permissions_changed", obj=connection, outcome="SUCCESS",
                 metadata={"provider": connection.provider, "granted": ",".join(granted)})
    return connection


def disconnect(*, connection, actor):
    """Revoke at the provider (best effort), then destroy the stored tokens."""
    _owned(connection, actor)
    spec = connection.spec
    if connection.status != Connection.Status.REVOKED and spec is not None:
        for field in (REFRESH, ACCESS):
            try:
                token = open_token(connection, field)
                if token:
                    get_adapter(spec).revoke(token)
                    break
            except Exception:  # noqa: BLE001 - local revocation must still happen
                continue
    with transaction.atomic():
        locked = Connection.objects.select_for_update().get(pk=connection.pk)
        wipe_tokens(locked)
        locked.status = Connection.Status.REVOKED
        locked.revoked_at = locked.revoked_at or timezone.now()
        locked.granted_capabilities = []
        locked.save()
    record_event(actor=actor, action="connector.revoked", obj=locked, outcome="SUCCESS", metadata={"provider": locked.provider})
    return locked


def _fresh_access_token(connection):
    token = open_token(connection, ACCESS)
    if connection.token_expires_at and connection.token_expires_at <= timezone.now() + timedelta(seconds=30):
        refresh_token = open_token(connection, REFRESH)
        if not refresh_token:
            raise ProviderAuthError("The saved sign-in expired. Reconnect to continue.")
        tokens = get_adapter(connection.spec).refresh(refresh_token)
        with transaction.atomic():
            locked = Connection.objects.select_for_update().get(pk=connection.pk)
            seal_tokens(locked, access_token=tokens.access_token, refresh_token=tokens.refresh_token or refresh_token)
            locked.token_expires_at = timezone.now() + timedelta(seconds=tokens.expires_in) if tokens.expires_in else None
            locked.save()
        connection.refresh_from_db()
        token = tokens.access_token
    return token


@contextmanager
def use_connection(connection, capability):
    """Yield (adapter, access token) for one capability the user granted. Marks bad sign-ins."""
    connection.refresh_from_db()
    spec = connection.spec
    if spec is None or not is_enabled(spec):
        raise ProviderError("This platform is not available right now.")
    if capability not in CAPABILITIES or not connection.allows(capability):
        raise PermissionDenied(f"{spec.name} is not allowed to {CAPABILITIES[capability].label.lower() if capability in CAPABILITIES else capability}.")
    require_activity_access(connection.owner)
    try:
        token = _fresh_access_token(connection)
        yield get_adapter(spec), token
    except ProviderAuthError:
        Connection.objects.filter(pk=connection.pk, status=Connection.Status.ACTIVE).update(status=Connection.Status.ERROR)
        raise
    Connection.objects.filter(pk=connection.pk).update(last_used_at=timezone.now())


def active_connections(user, capability=None):
    connections = [
        connection for connection in Connection.objects.filter(owner=user, status=Connection.Status.ACTIVE)
        if is_enabled(connection.spec)
    ]
    if capability:
        connections = [connection for connection in connections if connection.allows(capability)]
    return connections


def provider_cards(user):
    """Everything the Connections page shows, without any token material."""
    from .providers import SPECS

    current = {c.provider: c for c in Connection.objects.filter(owner=user).exclude(status=Connection.Status.REVOKED)}
    cards = []
    for spec in SPECS:
        connection = current.get(spec.slug)
        if not is_enabled(spec) and connection is None:
            cards.append({"spec": spec, "connection": None, "enabled": False})
            continue
        cards.append({"spec": spec, "connection": connection, "enabled": is_enabled(spec)})
    return cards
