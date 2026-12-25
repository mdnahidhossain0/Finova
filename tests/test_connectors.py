"""Platform connections: OAuth with PKCE against the sandbox provider, encrypted tokens, permissions, revocation."""

import base64
import os
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.connectors.crypto import ACCESS, REFRESH, open_token
from apps.connectors.models import Connection, SandboxGrant
from apps.connectors.providers import ProviderAuthError, get_spec, is_enabled
from apps.connectors.services import update_permissions, use_connection

pytestmark = pytest.mark.django_db

TEST_KEY = base64.b64encode(os.urandom(32)).decode()


@pytest.fixture(autouse=True)
def _keys(settings):
    settings.AI_CREDENTIAL_KEYS = {"t1": TEST_KEY}
    settings.AI_CREDENTIAL_ACTIVE_KEY_VERSION = "t1"
    settings.CONNECTORS_SANDBOX_ENABLED = True


@pytest.fixture
def user():
    return get_user_model().objects.create_user(email="shopper@example.com", password="Connect-pass-9", is_verified=True)


def connect_sandbox(client, slug="sandbox-volt", scopes=None):
    """Drive the whole browser flow: Connect -> consent page -> Allow -> callback."""
    start = client.get(reverse("connectors:connect", args=[slug]))
    assert start.status_code == 302
    authorize_url = start.url
    query = {key: values[0] for key, values in parse_qs(urlsplit(authorize_url).query).items()}
    consent = client.get(authorize_url)
    assert consent.status_code == 200
    chosen = scopes if scopes is not None else query["scope"].split()
    allow = client.post(reverse("connectors:sandbox_authorize"), {**query, "decision": "allow", "scopes": chosen})
    assert allow.status_code == 302
    callback = client.get(allow.url)
    return query, allow, callback


def test_connect_flow_stores_encrypted_tokens_and_grants_consented_permissions(client, user):
    client.force_login(user)

    query, allow, callback = connect_sandbox(client)

    assert query["code_challenge_method"] == "S256" and len(query["state"]) >= 20
    connection = Connection.objects.get(owner=user, provider="sandbox-volt")
    assert callback.url == reverse("connectors:detail", args=[connection.pk])
    assert connection.status == Connection.Status.ACTIVE
    assert connection.granted_capabilities == ["catalog.search", "cart.write", "order.place"]
    access = open_token(connection, ACCESS)
    refresh = open_token(connection, REFRESH)
    assert access.startswith("sbx_at_") and refresh.startswith("sbx_rt_")
    # Neither token is stored in the clear, at the connection or at the provider.
    assert access.encode() not in bytes(connection.access_token_ciphertext)
    grant = SandboxGrant.objects.get(account__owner=user)
    assert grant.access_token_hash != access and grant.code_hash is None
    assert AuditEvent.objects.filter(actor=user, action="connector.connected").exists()


def test_detail_page_never_renders_token_material(client, user):
    client.force_login(user)
    connect_sandbox(client)
    connection = Connection.objects.get(owner=user)

    page = client.get(reverse("connectors:detail", args=[connection.pk]))

    assert page.status_code == 200
    assert open_token(connection, ACCESS).encode() not in page.content
    assert b"sbx_" not in page.content


def test_ciphertext_is_bound_to_its_connection(client, user):
    client.force_login(user)
    connect_sandbox(client, "sandbox-volt")
    connect_sandbox(client, "sandbox-bazaarline")
    volt = Connection.objects.get(provider="sandbox-volt")
    bazaar = Connection.objects.get(provider="sandbox-bazaarline")
    bazaar.access_token_ciphertext, bazaar.access_token_nonce = volt.access_token_ciphertext, volt.access_token_nonce

    with pytest.raises(Exception):
        open_token(bazaar, ACCESS)


def test_callback_rejects_unknown_or_replayed_state(client, user):
    client.force_login(user)
    _, allow, first = connect_sandbox(client)
    assert first.status_code == 302

    replay = client.get(allow.url, follow=True)

    assert Connection.objects.filter(owner=user, status=Connection.Status.ACTIVE).count() == 1
    assert b"expired or did not start here" in replay.content
    forged = client.get(reverse("connectors:callback", args=["sandbox-volt"]), {"code": "x", "state": "forged"}, follow=True)
    assert b"expired or did not start here" in forged.content


def test_pkce_verifier_mismatch_is_rejected(client, user):
    client.force_login(user)
    start = client.get(reverse("connectors:connect", args=["sandbox-volt"]))
    query = {key: values[0] for key, values in parse_qs(urlsplit(start.url).query).items()}
    query["code_challenge"] = "A" * 43  # an attacker-chosen challenge the stored verifier won't match
    allow = client.post(reverse("connectors:sandbox_authorize"), {**query, "decision": "allow", "scopes": ["catalog.search"]})

    result = client.get(allow.url, follow=True)

    assert not Connection.objects.filter(owner=user).exists()
    assert b"could not be verified" in result.content


def test_authorize_rejects_foreign_redirect_uri(client, user):
    client.force_login(user)
    start = client.get(reverse("connectors:connect", args=["sandbox-volt"]))
    query = {key: values[0] for key, values in parse_qs(urlsplit(start.url).query).items()}
    query["redirect_uri"] = "https://attacker.example/callback/"

    assert client.get(reverse("connectors:sandbox_authorize"), query).status_code == 400


def test_denied_consent_creates_no_connection(client, user):
    client.force_login(user)
    start = client.get(reverse("connectors:connect", args=["sandbox-volt"]))
    query = {key: values[0] for key, values in parse_qs(urlsplit(start.url).query).items()}
    deny = client.post(reverse("connectors:sandbox_authorize"), {**query, "decision": "deny"})

    result = client.get(deny.url, follow=True)

    assert not Connection.objects.filter(owner=user).exists()
    assert b"access was declined" in result.content


def test_user_can_narrow_permissions_but_not_exceed_consent(client, user):
    client.force_login(user)
    connect_sandbox(client, scopes=["catalog.search"])
    connection = Connection.objects.get(owner=user)
    assert connection.granted_capabilities == ["catalog.search"]

    client.post(reverse("connectors:detail", args=[connection.pk]), {"capabilities": ["catalog.search", "cart.write"]})

    connection.refresh_from_db()
    assert connection.granted_capabilities == ["catalog.search"]
    client.post(reverse("connectors:detail", args=[connection.pk]), {})
    connection.refresh_from_db()
    assert connection.granted_capabilities == []
    with pytest.raises(PermissionDenied):
        with use_connection(connection, "catalog.search"):
            pass


def test_other_users_cannot_see_or_change_a_connection(client, user):
    client.force_login(user)
    connect_sandbox(client)
    connection = Connection.objects.get(owner=user)
    other = get_user_model().objects.create_user(email="other@example.com", password="Connect-pass-9", is_verified=True)
    client.force_login(other)

    assert client.get(reverse("connectors:detail", args=[connection.pk])).status_code == 404
    assert client.post(reverse("connectors:disconnect", args=[connection.pk])).status_code == 404
    with pytest.raises(PermissionDenied):
        update_permissions(connection=connection, actor=other, capabilities=[])


def test_disconnect_revokes_at_provider_and_wipes_tokens(client, user):
    client.force_login(user)
    connect_sandbox(client)
    connection = Connection.objects.get(owner=user)
    access = open_token(connection, ACCESS)

    response = client.post(reverse("connectors:disconnect", args=[connection.pk]))

    assert response.url == reverse("assistant:apps")
    connection.refresh_from_db()
    assert connection.status == Connection.Status.REVOKED
    assert bytes(connection.access_token_ciphertext) == b"" and bytes(connection.refresh_token_ciphertext) == b""
    assert connection.granted_capabilities == []
    assert SandboxGrant.objects.get(account__owner=user).revoked_at is not None
    from apps.connectors.providers.sandbox import authenticate

    with pytest.raises(ProviderAuthError):
        authenticate(get_spec("sandbox-volt"), access, "catalog.search")
    assert AuditEvent.objects.filter(actor=user, action="connector.revoked").exists()


def test_expired_access_token_is_refreshed_and_rotated(client, user):
    client.force_login(user)
    connect_sandbox(client)
    connection = Connection.objects.get(owner=user)
    old_access = open_token(connection, ACCESS)
    old_refresh = open_token(connection, REFRESH)
    Connection.objects.filter(pk=connection.pk).update(token_expires_at=timezone.now() - timedelta(minutes=1))

    with use_connection(connection, "catalog.search") as (adapter, token):
        offers = adapter.search(token, query="laptop", category="electronics")

    assert offers and token != old_access
    connection.refresh_from_db()
    assert open_token(connection, REFRESH) != old_refresh
    assert connection.token_expires_at > timezone.now()


def test_revoked_grant_marks_connection_for_reconnect(client, user):
    client.force_login(user)
    connect_sandbox(client)
    connection = Connection.objects.get(owner=user)
    SandboxGrant.objects.update(revoked_at=timezone.now())

    with pytest.raises(ProviderAuthError):
        with use_connection(connection, "catalog.search") as (adapter, token):
            adapter.search(token, query="laptop", category="electronics")

    connection.refresh_from_db()
    assert connection.status == Connection.Status.ERROR


def test_connections_page_lists_platforms_and_google_needs_configuration(client, user, settings):
    client.force_login(user)

    page = client.get(reverse("assistant:apps"))

    assert page.status_code == 200
    assert b"Volt Electronics" in page.content and b"Google (Gmail and Calendar)" in page.content
    assert b"Not configured" in page.content
    assert reverse("connectors:connect", args=["sandbox-volt"]).encode() in page.content
    assert reverse("connectors:connect", args=["google"]).encode() not in page.content
    assert client.get(reverse("connectors:connect", args=["google"])).status_code == 302
    assert not Connection.objects.filter(owner=user).exists()


def test_google_turns_on_with_env_credentials_and_uses_pkce(client, user, settings):
    settings.GOOGLE_OAUTH_CLIENT_ID = "test-client-id.apps.googleusercontent.com"
    settings.GOOGLE_OAUTH_CLIENT_SECRET = "test-secret"  # nosec B105 - test value
    assert is_enabled(get_spec("google"))
    client.force_login(user)

    start = client.get(reverse("connectors:connect", args=["google"]))

    parts = urlsplit(start.url)
    query = parse_qs(parts.query)
    assert parts.netloc == "accounts.google.com"
    assert query["code_challenge_method"] == ["S256"] and query["access_type"] == ["offline"]
    assert "https://www.googleapis.com/auth/gmail.readonly" in query["scope"][0]
    assert query["redirect_uri"] == ["http://testserver" + reverse("connectors:callback", args=["google"])]
    assert "test-secret" not in start.url


def test_google_callback_exchanges_code_with_mocked_endpoint(client, user, settings, monkeypatch):
    settings.GOOGLE_OAUTH_CLIENT_ID = "test-client-id"
    settings.GOOGLE_OAUTH_CLIENT_SECRET = "test-secret"  # nosec B105 - test value
    calls = []

    def fake_request(method, url, *, body=None, headers, allowed_hosts, timeout, max_bytes, params=None):
        calls.append((method, url, body, headers))
        if url.endswith("/token"):
            return 200, {"access_token": "ya29.test-access", "refresh_token": "1//test-refresh", "expires_in": 3599,
                         "scope": "openid email https://www.googleapis.com/auth/gmail.readonly"}
        return 200, {"email": "shopper@gmail.example"}

    monkeypatch.setattr("apps.connectors.providers.google.request_json_with_status", fake_request)
    client.force_login(user)
    start = client.get(reverse("connectors:connect", args=["google"]))
    state = parse_qs(urlsplit(start.url).query)["state"][0]

    client.get(reverse("connectors:callback", args=["google"]), {"code": "4/test-code", "state": state})

    connection = Connection.objects.get(owner=user, provider="google")
    assert connection.granted_capabilities == ["email.read"]
    assert connection.account_label == "shopper@gmail.example"
    assert open_token(connection, ACCESS) == "ya29.test-access"
    token_call = calls[0]
    assert token_call[3]["Content-Type"] == "application/x-www-form-urlencoded"
    assert b"code_verifier=" in token_call[2] and b"grant_type=authorization_code" in token_call[2]


def test_consent_decision_survives_double_submit_guard(client, user):
    """app.js disables the clicked submit button, so the decision must travel in a hidden field."""
    client.force_login(user)
    start = client.get(reverse("connectors:connect", args=["sandbox-volt"]))

    page = client.get(start.url).content.decode()

    assert '<input type="hidden" name="decision" value="allow">' in page
    assert '<input type="hidden" name="decision" value="deny">' in page
    assert 'name="decision" value="allow">Allow' not in page
