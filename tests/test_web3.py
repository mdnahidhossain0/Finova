import json

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.accounts.models import IdentityVerification
from apps.web3 import rpc

pytestmark = pytest.mark.django_db

ADDRESS = "0x000000000000000000000000000000000000dEaD"


@pytest.fixture
def user():
    return get_user_model().objects.create_user(email="holder@example.com", password="Wallet-pass-9", is_verified=True)


@pytest.fixture
def upstream(monkeypatch, settings):
    settings.ALCHEMY_API_KEY = "unit-test-key"
    calls = []

    def fake_post(url, *, payload, headers, allowed_hosts, timeout, max_bytes):
        calls.append({"url": url, "payload": payload, "allowed_hosts": allowed_hosts})
        if isinstance(payload, list):
            return 200, [{"jsonrpc": "2.0", "id": item["id"], "result": "0x1"} for item in payload]
        return 200, {"jsonrpc": "2.0", "id": payload["id"], "result": "0x10"}

    monkeypatch.setattr(rpc, "post_json_with_status", fake_post)
    return calls


def post_rpc(client, payload, chain_id=1, content_type="application/json"):
    return client.post(reverse("web3:rpc", kwargs={"chain_id": chain_id}), data=json.dumps(payload), content_type=content_type)


def call(method, params=None, call_id=1):
    return {"jsonrpc": "2.0", "id": call_id, "method": method, "params": params or []}


def test_wallet_page_requires_login_and_ships_public_configuration_only(client, user, settings):
    settings.ALCHEMY_API_KEY = "server-side-secret-key"
    settings.REOWN_PROJECT_ID = "public-project-id"
    assert client.get(reverse("web3:wallet")).status_code == 302

    client.force_login(user)
    response = client.get(reverse("web3:wallet"))
    body = response.content.decode()

    assert response.status_code == 200
    assert "server-side-secret-key" not in body
    assert "public-project-id" in body
    config = response.context["web3_config"]
    assert config["providerConfigured"] is True
    assert {chain["id"] for chain in config["chains"]} == {1, 10, 56, 137, 8453, 42161, 11155111}
    assert str(user.pk) != config["vaultNamespace"] and user.email not in body.split("web3-config")[1]


def test_wallet_page_security_headers_allow_only_walletconnect_camera_and_passkeys(client, user):
    client.force_login(user)
    wallet = client.get(reverse("web3:wallet"))
    other = client.get(reverse("wallet:send"))

    csp = wallet["Content-Security-Policy"]
    assert "script-src 'self';" in csp and "unsafe-eval" not in csp
    assert "connect-src 'self' wss://relay.walletconnect.org" in csp
    assert "frame-src https://verify.walletconnect.org" in csp
    assert "camera=(self)" in wallet["Permissions-Policy"]
    assert "publickey-credentials-get=(self)" in wallet["Permissions-Policy"]
    assert "walletconnect" not in other["Content-Security-Policy"]
    assert "camera=()" in other["Permissions-Policy"]


def test_relay_forwards_allowlisted_reads_without_exposing_the_provider_key(client, user, upstream):
    client.force_login(user)
    response = post_rpc(client, call("eth_getBalance", [ADDRESS, "latest"]), chain_id=137)

    assert response.status_code == 200
    assert response.json() == {"jsonrpc": "2.0", "id": 1, "result": "0x10"}
    assert upstream[0]["url"] == "https://polygon-mainnet.g.alchemy.com/v2/unit-test-key"
    assert upstream[0]["allowed_hosts"] == {"polygon-mainnet.g.alchemy.com"}
    assert "unit-test-key" not in response.content.decode()
    assert "no-store" in response["Cache-Control"]


def test_relay_strips_unknown_fields_and_supports_batches(client, user, upstream):
    client.force_login(user)
    payload = [call("eth_blockNumber", call_id=1), {**call("eth_chainId", call_id="b"), "extra": "x"}]
    response = post_rpc(client, payload)

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [1, "b"]
    assert all(set(item) == {"jsonrpc", "id", "method", "params"} for item in upstream[0]["payload"])


@pytest.mark.parametrize("method", [
    "eth_sign", "personal_sign", "eth_signTransaction", "eth_sendTransaction", "eth_signTypedData_v4",
    "eth_accounts", "personal_unlockAccount", "personal_importRawKey", "debug_traceTransaction",
    "admin_peers", "eth_getLogs", "web3_clientVersion",
])
def test_relay_rejects_signing_account_and_debug_methods(client, user, upstream, method):
    client.force_login(user)
    response = post_rpc(client, call(method, ["0x00"]))

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "method_not_allowed"
    assert upstream == []


def test_relay_rejects_a_batch_when_any_call_is_not_allowlisted(client, user, upstream):
    client.force_login(user)
    response = post_rpc(client, [call("eth_blockNumber"), call("personal_sign", ["0x00", ADDRESS], call_id=2)])

    assert response.status_code == 400
    assert upstream == []


@pytest.mark.parametrize("payload", [
    [], "eth_blockNumber", {"jsonrpc": "1.0", "id": 1, "method": "eth_blockNumber"},
    {"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": {"a": 1}},
    {"jsonrpc": "2.0", "id": True, "method": "eth_blockNumber"},
    {"jsonrpc": "2.0", "method": "eth_blockNumber"},
    [{"jsonrpc": "2.0", "id": n, "method": "eth_blockNumber"} for n in range(rpc.MAX_BATCH_SIZE + 1)],
])
def test_relay_rejects_malformed_requests(client, user, upstream, payload):
    client.force_login(user)
    assert post_rpc(client, payload).status_code == 400
    assert upstream == []


def test_relay_rejects_anonymous_unknown_chain_wrong_type_and_oversized_requests(client, user, upstream, settings):
    assert post_rpc(client, call("eth_blockNumber")).status_code == 401
    client.force_login(user)
    assert post_rpc(client, call("eth_blockNumber"), chain_id=5).status_code == 404
    assert post_rpc(client, call("eth_blockNumber"), content_type="text/plain").status_code == 415
    assert post_rpc(client, call("eth_call", ["0x" + "0" * rpc.MAX_REQUEST_BYTES])).status_code == 413
    assert client.get(reverse("web3:rpc", kwargs={"chain_id": 1})).status_code == 405
    settings.WEB3_TESTNETS_ENABLED = False
    assert post_rpc(client, call("eth_blockNumber"), chain_id=11155111).status_code == 404
    assert upstream == []


def test_relay_reports_missing_provider_configuration_instead_of_inventing_data(client, user, settings):
    settings.ALCHEMY_API_KEY = ""
    client.force_login(user)
    response = post_rpc(client, call("eth_getBalance", [ADDRESS, "latest"]))

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "provider_not_configured"
    assert "result" not in response.json()


@pytest.mark.parametrize("status,body,expected,code", [
    (429, None, 429, "provider_rate_limited"),
    (401, {"error": "Must be authenticated!"}, 503, "provider_not_configured"),
    (500, None, 502, "provider_unavailable"),
    (200, {"unexpected": True}, 502, "provider_unavailable"),
])
def test_relay_maps_provider_failures_to_explicit_errors(client, user, settings, monkeypatch, status, body, expected, code):
    settings.ALCHEMY_API_KEY = "unit-test-key"
    monkeypatch.setattr(rpc, "post_json_with_status", lambda *args, **kwargs: (status, body))
    client.force_login(user)
    response = post_rpc(client, call("eth_blockNumber"))

    assert response.status_code == expected
    assert response.json()["error"]["code"] == code
    assert "unit-test-key" not in response.content.decode()


def test_relay_passes_through_node_errors_and_hides_transport_exceptions(client, user, settings, monkeypatch):
    settings.ALCHEMY_API_KEY = "unit-test-key"
    client.force_login(user)
    revert = {"jsonrpc": "2.0", "id": 1, "error": {"code": 3, "message": "execution reverted: ERC20: transfer amount exceeds balance"}}
    monkeypatch.setattr(rpc, "post_json_with_status", lambda *args, **kwargs: (400, revert))
    assert post_rpc(client, call("eth_estimateGas", [{"to": ADDRESS}])).json() == revert

    def boom(*args, **kwargs):
        raise OSError("connect to https://eth-mainnet.g.alchemy.com/v2/unit-test-key failed")

    monkeypatch.setattr(rpc, "post_json_with_status", boom)
    response = post_rpc(client, call("eth_blockNumber"))
    assert response.status_code == 502
    assert "unit-test-key" not in response.content.decode()


def test_view_only_users_can_read_but_broadcast_requires_approved_kyc(client, user, upstream, settings):
    settings.KYC_ENFORCEMENT_ENABLED = True
    client.force_login(user)
    signed = call("eth_sendRawTransaction", ["0x02f86b"])

    assert post_rpc(client, call("eth_getBalance", [ADDRESS, "latest"])).status_code == 200
    blocked = post_rpc(client, signed)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "kyc_required"
    assert len(upstream) == 1
    assert client.get(reverse("web3:wallet")).context["web3_config"]["canBroadcast"] is False

    IdentityVerification.objects.create(
        user=user,
        status=IdentityVerification.Status.APPROVED,
        legal_name="Test Holder",
        date_of_birth="1990-01-01",
        country_code="BD",
        document_type=IdentityVerification.DocumentType.PASSPORT,
        document_number_nonce=b"0" * 12,
        document_number_ciphertext=b"encrypted",
        document_number_last4="0000",
    )
    user.refresh_from_db()
    assert post_rpc(client, signed).status_code == 200
    assert upstream[-1]["payload"]["method"] == "eth_sendRawTransaction"
    assert client.get(reverse("web3:wallet")).context["web3_config"]["canBroadcast"] is True


def test_broadcasts_are_rate_limited_per_user(client, user, upstream, settings, monkeypatch):
    settings.RATE_LIMIT_ENABLED = True
    seen = []

    def fake_consume(scope, identity, *, limit, window):
        seen.append((scope, identity, limit, window))
        return (scope != "web3-broadcast", 120)

    monkeypatch.setattr("apps.web3.views.consume_limit", fake_consume)
    monkeypatch.setattr("security.rate_limits.consume_limit", fake_consume)
    client.force_login(user)
    response = post_rpc(client, call("eth_sendRawTransaction", ["0x02f86b"]))

    assert response.status_code == 429
    assert response["Retry-After"] == "120"
    assert ("web3-rpc", str(user.pk), 240, 60) in seen
    assert not any(scope == "activity" for scope, *_ in seen)
    assert upstream == []


def test_disabled_wallet_hides_the_page_relay_and_navigation(client, user, settings):
    client.force_login(user)
    assert b"Web3 Wallet" in client.get(reverse("wallet:send")).content
    settings.WEB3_WALLET_ENABLED = False

    assert client.get(reverse("web3:wallet")).status_code == 404
    assert post_rpc(client, call("eth_blockNumber")).status_code == 404
    assert b"Web3 Wallet" not in client.get(reverse("wallet:send")).content


def test_server_has_no_storage_for_wallet_secrets():
    from django.apps import apps as django_apps

    assert list(django_apps.get_app_config("web3").get_models()) == []
    forbidden = ("mnemonic", "seed_phrase", "private_key", "keystore")
    for model in django_apps.get_models():
        for field in model._meta.get_fields():
            assert not any(word in field.name.lower() for word in forbidden), f"{model.__name__}.{field.name}"
