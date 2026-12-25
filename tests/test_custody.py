import base64
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.db import close_old_connections
from django.urls import reverse

from apps.wallet import custody
from apps.wallet.fireblocks import (
    FireblocksClient,
    FireblocksRejected,
    FireblocksUnavailable,
    WebhookRejected,
    is_configured,
    ready_networks,
    verify_webhook,
)
from apps.wallet.models import ChainDeposit, ChainWithdrawal, CustodyVault, DepositAddress, LedgerEntry, RiskAddress, WalletAccount
from apps.wallet.services import ensure_wallets, transfer_limit_status


pytestmark = pytest.mark.django_db(transaction=True)

PASSWORD = "Custody-pass-9"
POLYGON_ADDRESS = "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed"
PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PRIVATE_PEM = PRIVATE_KEY.private_bytes(
    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
).decode()


def b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def jwk():
    numbers = PRIVATE_KEY.public_key().public_numbers()
    return {
        "kid": "test-key",
        "kty": "RSA",
        "n": b64url(numbers.n.to_bytes((numbers.n.bit_length() + 7) // 8, "big")),
        "e": b64url(numbers.e.to_bytes(3, "big")),
    }


def webhook_signature(body, *, alg="RS512", kid="test-key"):
    header = b64url(json.dumps({"alg": alg, "kid": kid}).encode())
    signature = PRIVATE_KEY.sign(f"{header}.{b64url(body)}".encode(), padding.PKCS1v15(), hashes.SHA512())
    return f"{header}..{b64url(signature)}"


class FakeClient:
    def __init__(self):
        self.created = []
        self.transactions = {}
        self.create_error = None
        self.lookup = None
        self.activate_error = None
        self.vaults = 0

    def create_vault(self, owner_id):
        self.vaults += 1
        return {"id": f"vault-{owner_id}"}

    def activate_asset(self, vault_id, asset):
        if self.activate_error:
            raise self.activate_error
        return {"id": asset, "address": POLYGON_ADDRESS, "tag": ""}

    def vault_addresses(self, vault_id, asset):
        return [{"address": POLYGON_ADDRESS, "tag": ""}]

    def create_withdrawal(self, **kwargs):
        self.created.append(kwargs)
        if self.create_error:
            raise self.create_error
        return {"id": f"fb-{kwargs['external_id']}", "status": "SUBMITTED"}

    def transaction_by_external_id(self, external_id):
        if self.lookup is None:
            raise FireblocksRejected("Not found.")
        return self.lookup

    def transaction(self, transaction_id):
        return self.transactions[transaction_id]


@pytest.fixture
def client_api():
    fake = FakeClient()
    with patch("apps.wallet.custody.get_client", return_value=fake), patch("apps.wallet.custody._enqueue_withdrawal"):
        yield fake


@pytest.fixture
def configured(settings):
    settings.FIREBLOCKS_ENABLED = True
    settings.FIREBLOCKS_API_KEY = "test-api-key"
    settings.FIREBLOCKS_SECRET_KEY = PRIVATE_PEM
    settings.FIREBLOCKS_WORKSPACE_ID = "workspace-1"
    settings.FIREBLOCKS_TREASURY_VAULT_ID = "treasury"
    settings.FIREBLOCKS_ASSET_IDS = {"TON": "TEST_USDT_TON", "POLYGON": "TEST_USDT_POLYGON"}
    return settings


@pytest.fixture
def user(configured):
    item = get_user_model().objects.create_user(email="custody@example.com", password=PASSWORD, is_verified=True)
    ensure_wallets(item)
    return item


@pytest.fixture
def address(user, client_api):
    return custody.deposit_address_for(user, "POLYGON")


def wallet(owner):
    return WalletAccount.objects.get(owner=owner, currency="USDT")


def deposit_data(address, **overrides):
    return {
        "id": "incoming-1",
        "status": "COMPLETED",
        "assetId": "TEST_USDT_POLYGON",
        "amountInfo": {"amount": "100.00"},
        "source": {"type": "UNKNOWN"},
        "destination": {"type": "VAULT_ACCOUNT", "id": address.vault.vault_id},
        "destinationAddress": address.address,
        "txHash": "0xdeposit",
        **overrides,
    }


def fund(address, amount="100.00", tx_id="incoming-1"):
    custody.apply_transaction(deposit_data(address, id=tx_id, amountInfo={"amount": amount}))


def withdraw(owner, amount_minor=2_000, key="withdrawal-1", destination=POLYGON_ADDRESS, network="POLYGON"):
    return custody.request_withdrawal(
        owner=owner, network=network, destination=destination, amount_minor=amount_minor,
        idempotency_key=key, step_up_verified=True,
    )


def outgoing(item, **overrides):
    return {
        "id": f"fb-{item.pk}",
        "externalTxId": str(item.pk),
        "status": "COMPLETED",
        "assetId": "TEST_USDT_POLYGON",
        "amountInfo": {"amount": custody.format_amount(item.amount_minor)},
        "source": {"type": "VAULT_ACCOUNT", "id": "treasury"},
        "destination": {"type": "ONE_TIME_ADDRESS"},
        "destinationAddress": item.destination.lower(),
        "txHash": "0xsent",
        **overrides,
    }


# Configuration


def test_custody_is_off_by_default_and_pages_stay_closed(client, django_user_model):
    item = django_user_model.objects.create_user(email="off@example.com", password=PASSWORD, is_verified=True)
    client.force_login(item)

    assert ready_networks() == []
    assert b"Deposit addresses are not active yet" in client.get(reverse("money_requests:deposit")).content
    assert client.post(reverse("wallet:fireblocks_webhook"), b"{}", content_type="application/json").status_code == 404
    with pytest.raises(ValidationError, match="not available"):
        custody.request_withdrawal(owner=item, network="TON", destination="x", amount_minor=100, idempotency_key="k")


def test_non_sandbox_url_needs_explicit_approval(configured):
    assert is_configured("POLYGON")
    configured.FIREBLOCKS_BASE_URL = "https://api.fireblocks.io/v1"
    assert not is_configured("POLYGON")
    configured.FIREBLOCKS_ALLOW_NON_SANDBOX = True
    assert is_configured("POLYGON")
    configured.FIREBLOCKS_BASE_URL = "https://example.com/v1"
    assert not is_configured("POLYGON")


def test_workspace_and_asset_are_required(configured):
    configured.FIREBLOCKS_ASSET_IDS = {"TON": "", "POLYGON": "TEST_USDT_POLYGON"}
    assert ready_networks() == ["POLYGON"]
    configured.FIREBLOCKS_WORKSPACE_ID = ""
    assert ready_networks() == []


def test_api_token_follows_fireblocks_format(configured):
    body = b'{"amount":"1.00"}'
    header, claims, signature = FireblocksClient()._token("/v1/transactions", body).split(".")
    decoded = json.loads(base64.urlsafe_b64decode(claims + "=" * (-len(claims) % 4)))

    assert json.loads(base64.urlsafe_b64decode(header + "=" * (-len(header) % 4)))["alg"] == "RS256"
    assert decoded["uri"] == "/v1/transactions"
    assert decoded["sub"] == "test-api-key"
    assert decoded["bodyHash"] == hashlib.sha256(body).hexdigest()
    assert decoded["exp"] - decoded["iat"] < 30
    PRIVATE_KEY.public_key().verify(
        base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4)),
        f"{header}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256(),
    )


# Webhooks


def test_webhook_signature_checks():
    body = b'{"ok":true}'
    with patch("apps.wallet.fireblocks._jwks_keys", return_value={"test-key": jwk()}):
        verify_webhook(body, webhook_signature(body))
        for bad in (webhook_signature(b"changed"), webhook_signature(body, alg="RS256"), webhook_signature(body, kid="other"), "", "a.b.c"):
            with pytest.raises(WebhookRejected):
                verify_webhook(body, bad)


def post_webhook(client, event, signature=None):
    body = json.dumps(event).encode()
    return client.post(
        reverse("wallet:fireblocks_webhook"), body, content_type="application/json",
        headers={"Fireblocks-Webhook-Signature": signature if signature is not None else webhook_signature(body)},
    )


def event_for(data, **overrides):
    return {"id": "event-1", "eventType": "transaction.status.updated", "workspaceId": "workspace-1", "data": data, **overrides}


def test_webhook_credits_only_details_read_from_fireblocks(client, user, address, client_api):
    client_api.transactions["incoming-1"] = deposit_data(address, amountInfo={"amount": "12.00"})
    forged = deposit_data(address, amountInfo={"amount": "9999.00"})
    with patch("apps.wallet.fireblocks._jwks_keys", return_value={"test-key": jwk()}):
        assert post_webhook(client, event_for(forged)).status_code == 200
        assert post_webhook(client, event_for(forged)).status_code == 200

    assert wallet(user).balance_minor == 1_200
    assert ChainDeposit.objects.count() == 1


def test_webhook_rejects_bad_signature_and_other_workspace(client, user, address, client_api):
    client_api.transactions["incoming-1"] = deposit_data(address)
    with patch("apps.wallet.fireblocks._jwks_keys", return_value={"test-key": jwk()}):
        assert post_webhook(client, event_for(deposit_data(address)), signature="bad").status_code == 401
        other = event_for(deposit_data(address), workspaceId="someone-else")
        assert post_webhook(client, other).status_code == 403

    assert wallet(user).balance_minor == 0


def test_webhook_asks_for_retry_when_fireblocks_is_down(client, user, address, client_api):
    client_api.transaction = lambda _: (_ for _ in ()).throw(FireblocksUnavailable("down"))
    with patch("apps.wallet.fireblocks._jwks_keys", return_value={"test-key": jwk()}):
        assert post_webhook(client, event_for(deposit_data(address))).status_code == 503
        assert post_webhook(client, event_for(deposit_data(address, status="CONFIRMING"))).status_code == 200


# Deposits


def test_deposit_address_is_created_once_per_network(user, client_api):
    first = custody.deposit_address_for(user, "POLYGON")
    second = custody.deposit_address_for(user, "POLYGON")
    client_api.activate_error = FireblocksRejected("Already active.")
    custody.deposit_address_for(user, "TON")

    assert first.pk == second.pk
    assert client_api.vaults == 1
    assert CustodyVault.objects.count() == 1
    assert DepositAddress.objects.count() == 2


def test_deposit_page_creates_and_shows_address(client, user, client_api):
    client.force_login(user)
    response = client.post(reverse("money_requests:deposit"), {"network": "POLYGON"}, follow=True)

    assert POLYGON_ADDRESS.encode() in response.content
    assert b"Show TON address" in response.content
    assert b"can be lost" in response.content


def test_deposit_credits_once_through_a_balanced_ledger(user, address):
    fund(address)
    fund(address)

    assert wallet(user).balance_minor == 10_000
    item = ChainDeposit.objects.get()
    assert item.status == ChainDeposit.Status.CREDITED
    entries = LedgerEntry.objects.filter(transaction=item.ledger_transaction)
    assert sorted(entry.direction for entry in entries) == ["CREDIT", "DEBIT"]
    call_command("reconcile_ledger")


def test_deposit_rounds_down_and_skips_small_amounts(user, address):
    fund(address, "5.019999", "rounded")
    fund(address, "0.99", "small")

    assert wallet(user).balance_minor == 501
    assert ChainDeposit.objects.get(provider_tx_id="rounded").amount == Decimal("5.019999")
    assert ChainDeposit.objects.get(provider_tx_id="small").status == ChainDeposit.Status.BELOW_MINIMUM


@pytest.mark.parametrize(
    "overrides",
    [
        {"assetId": "FAKE_USDT"},
        {"destination": {"type": "VAULT_ACCOUNT", "id": "unknown"}},
        {"source": {"type": "VAULT_ACCOUNT", "id": "treasury"}},
        {"status": "CONFIRMING"},
        {"status": "FAILED"},
    ],
)
def test_deposit_ignores_unsafe_or_unfinished_transactions(user, address, overrides):
    custody.apply_transaction(deposit_data(address, **overrides))

    assert wallet(user).balance_minor == 0
    assert not ChainDeposit.objects.exists()


def test_failed_status_after_credit_goes_to_review_without_changing_balance(user, address):
    fund(address)
    custody.apply_transaction(deposit_data(address, status="FAILED"))

    assert wallet(user).balance_minor == 10_000
    assert ChainDeposit.objects.get().status == ChainDeposit.Status.REVIEW


# Withdrawals


def test_withdrawal_reserves_amount_and_fee_until_settled(user, address, client_api):
    fund(address)
    item = withdraw(user)

    account = wallet(user)
    assert (account.balance_minor, account.reserved_minor) == (10_000, 2_010)
    assert item.status == ChainWithdrawal.Status.PENDING
    assert withdraw(user).pk == item.pk
    assert wallet(user).reserved_minor == 2_010
    with pytest.raises(ValidationError, match="already used"):
        withdraw(user, amount_minor=2_100)


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"amount_minor": 99}, "minimum"),
        ({"amount_minor": 9_991}, "more than your available"),
        ({"destination": "EQnot-valid"}, "failed Polygon"),
        ({"destination": "0xc2132D05D31c914a87C6611C10748AEb04B58e8F"}, "USDT contract"),
        ({"network": "TRON"}, "not available"),
    ],
)
def test_withdrawal_rejects_unsafe_requests(user, address, kwargs, message):
    fund(address)
    with pytest.raises(ValidationError, match=message):
        withdraw(user, **kwargs)

    assert wallet(user).reserved_minor == 0
    assert not ChainWithdrawal.objects.exists()


def test_withdrawal_blocks_watchlisted_address_and_needs_verified_user(user, address):
    fund(address)
    RiskAddress.objects.create(network="POLYGON", address=POLYGON_ADDRESS.lower(), reason="Known scam.")
    with pytest.raises(ValidationError, match="Known scam"):
        withdraw(user)
    get_user_model().objects.filter(pk=user.pk).update(is_verified=False)
    with pytest.raises(PermissionDenied):
        withdraw(user, key="unverified")


def test_withdrawals_share_the_daily_limit(user, address):
    fund(address, "2000.00")
    withdraw(user, amount_minor=90_000)

    assert transfer_limit_status(user)["USDT"]["sent_minor"] == 90_000
    with pytest.raises(ValidationError, match="Daily transfer limit"):
        withdraw(user, amount_minor=10_001, key="over-limit")


def test_concurrent_withdrawals_cannot_double_spend(user, address):
    fund(address, "30.00")
    barrier = Barrier(4)

    def attempt(index):
        close_old_connections()
        try:
            barrier.wait(timeout=5)
            withdraw(user, key=f"parallel-{index}")
            return "accepted"
        except ValidationError:
            return "rejected"
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = sorted(pool.map(attempt, range(4)))

    assert results == ["accepted", "rejected", "rejected", "rejected"]
    assert wallet(user).reserved_minor == 2_010


def test_submit_sends_one_stable_external_id(user, address, client_api):
    fund(address)
    item = withdraw(user)

    assert custody.submit_withdrawal(item.pk).status == ChainWithdrawal.Status.SUBMITTED
    custody.submit_withdrawal(item.pk)

    assert len(client_api.created) == 1
    assert client_api.created[0]["external_id"] == str(item.pk)
    assert client_api.created[0]["amount"] == "20.00"


def test_unknown_submit_outcome_keeps_funds_reserved_and_can_retry(user, address, client_api):
    fund(address)
    item = withdraw(user)
    client_api.create_error = FireblocksUnavailable("timeout")
    with pytest.raises(FireblocksUnavailable):
        custody.submit_withdrawal(item.pk)

    item.refresh_from_db()
    assert item.status == ChainWithdrawal.Status.PENDING
    assert wallet(user).reserved_minor == 2_010
    client_api.create_error = None
    assert custody.submit_withdrawal(item.pk).status == ChainWithdrawal.Status.SUBMITTED
    assert {call["external_id"] for call in client_api.created} == {str(item.pk)}


def test_refused_submit_releases_funds_unless_first_attempt_exists(user, address, client_api):
    fund(address)
    existing = withdraw(user, key="existing")
    refused = withdraw(user, key="refused")
    client_api.create_error = FireblocksRejected("Refused.")
    client_api.lookup = {"id": "already-there"}

    assert custody.submit_withdrawal(existing.pk).provider_tx_id == "already-there"
    assert wallet(user).reserved_minor == 4_020
    client_api.lookup = None
    assert custody.submit_withdrawal(refused.pk).status == ChainWithdrawal.Status.FAILED
    assert wallet(user).reserved_minor == 2_010


def test_completed_withdrawal_settles_once_and_keeps_ledger_valid(user, address, client_api):
    fund(address)
    item = withdraw(user)
    custody.submit_withdrawal(item.pk)
    custody.apply_transaction(outgoing(item))
    custody.apply_transaction(outgoing(item))

    item.refresh_from_db()
    account = wallet(user)
    assert item.status == ChainWithdrawal.Status.COMPLETED
    assert item.tx_hash == "0xsent"
    assert (account.balance_minor, account.reserved_minor) == (7_990, 0)
    assert WalletAccount.objects.get(owner__email=custody.FEES_EMAIL).balance_minor == 10
    assert WalletAccount.objects.get(owner__email=custody.CLEARING_EMAIL).balance_minor == -8_000
    call_command("reconcile_ledger")


@pytest.mark.parametrize("status", ["FAILED", "CANCELLED", "BLOCKED", "REJECTED"])
def test_failed_withdrawal_releases_funds(user, address, status):
    fund(address)
    item = withdraw(user)
    custody.apply_transaction(outgoing(item, status=status))

    item.refresh_from_db()
    account = wallet(user)
    assert item.status == ChainWithdrawal.Status.FAILED
    assert (account.balance_minor, account.reserved_minor) == (10_000, 0)


@pytest.mark.parametrize(
    "overrides",
    [
        {"assetId": "FAKE_USDT"},
        {"amountInfo": {"amount": "19.99"}},
        {"destinationAddress": "0xfB6916095ca1df60bB79Ce92cE3Ea74c37c5d359"},
        {"source": {"type": "VAULT_ACCOUNT", "id": "other"}},
    ],
)
def test_mismatched_completion_stays_reserved_for_review(user, address, overrides):
    fund(address)
    item = withdraw(user)
    custody.apply_transaction(outgoing(item, **overrides))

    item.refresh_from_db()
    account = wallet(user)
    assert item.status == ChainWithdrawal.Status.REVIEW
    assert (account.balance_minor, account.reserved_minor) == (10_000, 2_010)


def test_conflicting_final_statuses_go_to_review(user, address):
    fund(address)
    completed = withdraw(user, key="completed")
    failed = withdraw(user, key="failed")
    custody.apply_transaction(outgoing(completed))
    custody.apply_transaction(outgoing(completed, status="FAILED"))
    custody.apply_transaction(outgoing(failed, status="FAILED"))
    custody.apply_transaction(outgoing(failed))

    completed.refresh_from_db()
    failed.refresh_from_db()
    assert completed.status == ChainWithdrawal.Status.REVIEW
    assert failed.status == ChainWithdrawal.Status.REVIEW
    assert wallet(user).balance_minor == 7_990


def external_payload(**overrides):
    return {"network": "POLYGON", "destination": POLYGON_ADDRESS, "amount": "20.00", "confirm_network": "on", **overrides}


def test_web_flow_needs_review_and_password(client, user, address, client_api):
    fund(address)
    client.force_login(user)
    response = client.post(reverse("wallet:external_transfer"), external_payload())
    assert b"Confirm and send" in response.content
    assert b"20.10 USDT" in response.content

    response = client.post(reverse("wallet:withdrawal_confirm"), {"password": "wrong"})
    assert response.url == reverse("wallet:external_transfer")
    assert not ChainWithdrawal.objects.exists()

    client.post(reverse("wallet:external_transfer"), external_payload())
    response = client.post(reverse("wallet:withdrawal_confirm"), {"password": PASSWORD}, follow=True)
    item = ChainWithdrawal.objects.get()
    assert response.redirect_chain[-1][0] == reverse("wallet:withdrawal_detail", args=[item.pk])
    assert b"Waiting to send" in response.content
    assert client.post(reverse("wallet:withdrawal_confirm"), {"password": PASSWORD}).url == reverse("wallet:external_transfer")
    assert ChainWithdrawal.objects.count() == 1


def test_web_flow_enforces_minimum_and_owner_scope(client, user, address, django_user_model):
    fund(address)
    item = withdraw(user)
    other = django_user_model.objects.create_user(email="other-custody@example.com", password=PASSWORD, is_verified=True)
    client.force_login(other)
    assert client.get(reverse("wallet:withdrawal_detail", args=[item.pk])).status_code == 404

    client.force_login(user)
    response = client.post(reverse("wallet:external_transfer"), external_payload(amount="0.50"))
    assert b"minimum withdrawal" in response.content
    assert "withdrawal_draft" not in client.session


def test_reconcile_submits_pending_and_refreshes_submitted(user, address, client_api, capsys):
    fund(address)
    pending = withdraw(user, key="pending")
    submitted = withdraw(user, key="submitted")
    custody.submit_withdrawal(submitted.pk)
    submitted.refresh_from_db()
    client_api.transactions[submitted.provider_tx_id] = outgoing(submitted)
    ChainWithdrawal.objects.update(updated_at="2026-01-01T00:00:00Z")

    call_command("reconcile_custody")

    pending.refresh_from_db()
    submitted.refresh_from_db()
    assert pending.status == ChainWithdrawal.Status.SUBMITTED
    assert submitted.status == ChainWithdrawal.Status.COMPLETED
    assert "Checked 2 withdrawal(s)" in capsys.readouterr().out
