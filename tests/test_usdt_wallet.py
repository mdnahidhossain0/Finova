import base64
import binascii
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import CommandError, call_command
from django.db import IntegrityError, close_old_connections, transaction
from django.urls import reverse
from django.utils import timezone

from apps.agentguard.models import AgentTask, TaskPolicyVersion
from apps.agentguard.services import fund_payment
from apps.money_requests.models import MoneyRequest
from apps.money_requests.services import create_request, respond
from apps.wallet.intelligence import assess_external_transaction
from apps.wallet.models import LedgerEntry, LedgerTransaction, RiskAddress, Transfer, WalletAccount
from apps.wallet.networks import WALLET_NETWORKS, eip55_checksum, is_valid_address, keccak256
from apps.wallet.services import (
    CONVERSION_TRANSACTION_TYPE,
    convert_usd_to_usdt,
    ensure_wallets,
    legacy_wallets,
    post_transfer,
)


pytestmark = pytest.mark.django_db(transaction=True)

PASSWORD = "Transfer-pass-9"
POLYGON_ADDRESS = "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed"


def ton_address(flag=0x51, fill=7):
    body = bytes([flag, 0]) + bytes([fill]) * 32
    return base64.urlsafe_b64encode(body + binascii.crc_hqx(body, 0).to_bytes(2, "big")).decode()


def balance(user, currency="USDT"):
    return WalletAccount.objects.get(owner=user, currency=currency).balance_minor


def fund(user, amount_minor, currency="USDT", reserved_minor=0):
    account, _ = WalletAccount.objects.get_or_create(owner=user, currency=currency)
    account.balance_minor = amount_minor
    account.reserved_minor = reserved_minor
    account.save(update_fields=["balance_minor", "reserved_minor"])
    return account


def send(sender, recipient, amount_minor, key, currency="USDT"):
    return post_transfer(
        sender=sender,
        recipient=recipient,
        amount_minor=amount_minor,
        currency=currency,
        idempotency_key=key,
        step_up_verified=True,
    )


@pytest.fixture
def users():
    model = get_user_model()
    sender = model.objects.create_user(email="usdt-sender@example.com", password=PASSWORD, is_verified=True)
    recipient = model.objects.create_user(email="usdt-recipient@example.com", password=PASSWORD, is_verified=True)
    ensure_wallets(sender)
    ensure_wallets(recipient)
    fund(sender, 10_000)
    return sender, recipient


# USDT-only rule


def test_new_users_only_get_a_usdt_wallet(users):
    sender, _ = users

    assert [wallet.currency for wallet in ensure_wallets(sender)] == ["USDT"]
    assert list(WalletAccount.objects.filter(owner=sender).values_list("currency", flat=True)) == ["USDT"]


@pytest.mark.parametrize("currency", ["USD", "BDT", "CNY", "BTC"])
def test_transfer_service_rejects_other_assets(users, currency):
    sender, recipient = users
    if currency != "BTC":
        fund(sender, 10_000, currency=currency)

    with pytest.raises(ValidationError, match="Only USDT"):
        send(sender, recipient, 100, f"bad-{currency}", currency=currency)

    assert not Transfer.objects.exists()


def test_transfer_form_rejects_tampered_asset(client, users):
    sender, recipient = users
    client.force_login(sender)

    response = client.post(
        reverse("wallet:transfer_new"),
        {"recipient_key": recipient.transfer_key, "amount": "1.00", "currency": "USD"},
    )

    assert response.status_code == 200
    assert b"Only USDT can be sent or received" in response.content
    assert "transfer_draft" not in client.session


def test_transfer_form_offers_no_other_currency(client, users):
    sender, _ = users
    client.force_login(sender)

    response = client.get(reverse("wallet:transfer_new"))

    assert b"<select" not in response.content
    assert b"BDT" not in response.content
    assert b"CNY" not in response.content


def test_stale_non_usdt_review_cannot_be_confirmed(client, users):
    sender, recipient = users
    fund(sender, 10_000, currency="USD")
    client.force_login(sender)
    session = client.session
    session["transfer_draft"] = {
        "recipient_id": recipient.pk,
        "recipient_name": recipient.public_name,
        "recipient_key": recipient.transfer_key,
        "amount_minor": 100,
        "amount": "1.00",
        "currency": "USD",
        "idempotency_key": "stale-usd",
        "created_at": timezone.now().isoformat(),
    }
    session.save()

    response = client.post(reverse("wallet:transfer_confirm"), {"password": PASSWORD})

    assert response.url == reverse("wallet:transfer_new")
    assert balance(sender, "USD") == 10_000
    assert not Transfer.objects.exists()


def test_money_requests_are_usdt_only(client, users):
    sender, recipient = users
    with pytest.raises(ValidationError, match="Only USDT"):
        create_request(requester=recipient, payer=sender, amount_minor=100, currency="USD")

    client.force_login(recipient)
    response = client.post(
        reverse("money_requests:create"),
        {"payer_key": sender.transfer_key, "amount": "1.00", "currency": "CNY"},
    )

    assert response.status_code == 200
    assert not MoneyRequest.objects.exists()


def test_older_pending_request_cannot_move_non_usdt_funds(users):
    sender, recipient = users
    fund(sender, 10_000, currency="USD")
    item = MoneyRequest.objects.create(
        requester=recipient,
        payer=sender,
        amount_minor=100,
        currency="USD",
        expires_at=timezone.now() + timedelta(days=1),
    )

    with pytest.raises(ValidationError, match="Only USDT"):
        respond(request_id=item.pk, actor=sender, accept=True, step_up_verified=True)

    assert balance(sender, "USD") == 10_000
    assert respond(request_id=item.pk, actor=sender, accept=False).status == MoneyRequest.Status.DECLINED


def test_agentguard_funding_is_usdt_only(users):
    owner, worker = users
    fund(owner, 10_000, currency="USD")
    fund(worker, 0, currency="USD")
    task = AgentTask.objects.create(owner=owner, worker=worker, title="Legacy", deadline=timezone.now() + timedelta(days=1))
    TaskPolicyVersion.objects.create(
        task=task, version=1, max_spend_minor=1_000, currency="USD",
        allowed_tools=["catalog.search"], allowed_actions=["purchase"], allowed_recipient_ids=[str(worker.pk)],
    )

    with pytest.raises(ValidationError, match="Only USDT"):
        fund_payment(task=task, amount_minor=100, currency="USD", idempotency_key="legacy")


def test_dashboard_shows_usdt_and_marks_older_balances_read_only(client, users):
    sender, _ = users
    fund(sender, 2_500, currency="BDT")
    fund(sender, 0, currency="CNY")
    client.force_login(sender)

    response = client.get(reverse("dashboard"))

    assert response.status_code == 200
    assert b"100.00" in response.content
    assert b"Older balances" in response.content
    assert b"BDT" in response.content
    assert b"CNY" not in response.content
    assert sender.transfer_key.encode() in response.content
    assert [wallet.currency for wallet in legacy_wallets(sender)] == ["BDT"]


# Network rules


def test_keccak_and_eip55_match_published_vectors():
    assert keccak256(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
    for address in (
        POLYGON_ADDRESS,
        "0xfB6916095ca1df60bB79Ce92cE3Ea74c37c5d359",
        "0xdbF03B407c01E7cD3CBea99509d93f8DDDC8C6FB",
        "0xD1220A0cf47c7B9Be7A2E6BA89F429762e7b9aDb",
    ):
        assert eip55_checksum(address.lower()) == address


def test_only_ton_and_polygon_are_offered():
    assert set(WALLET_NETWORKS) == {"TON", "POLYGON"}


@pytest.mark.parametrize(
    ("network", "address", "expected"),
    [
        ("TON", ton_address(), True),
        ("TON", ton_address(flag=0x11), True),
        ("TON", "0:" + "ab" * 32, True),
        ("TON", ton_address(flag=0xD1), False),  # Testnet flag.
        ("TON", ton_address()[:-1] + ("A" if ton_address()[-1] != "A" else "B"), False),
        ("TON", POLYGON_ADDRESS, False),
        ("POLYGON", POLYGON_ADDRESS, True),
        ("POLYGON", POLYGON_ADDRESS.lower(), True),
        ("POLYGON", POLYGON_ADDRESS.replace("a", "A", 1), False),  # Broken checksum.
        ("POLYGON", "0x" + "0" * 40, False),
        ("POLYGON", ton_address(), False),
        ("TRON", "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t", False),
    ],
)
def test_address_rules(network, address, expected):
    assert is_valid_address(network, address) is expected


def external_payload(**overrides):
    return {
        "network": "POLYGON",
        "destination": POLYGON_ADDRESS,
        "amount": "5.00",
        "confirm_network": "on",
        **overrides,
    }


def test_external_check_passes_but_moves_no_funds(client, users):
    sender, _ = users
    client.force_login(sender)

    response = client.post(reverse("wallet:external_transfer"), external_payload())

    assert response.status_code == 200
    assert response.context["assessment"]["status"] == "PASS"
    assert response.context["assessment"]["broadcast"] is False
    assert b"No funds moved" in response.content
    assert balance(sender) == 10_000
    assert not LedgerTransaction.objects.exists()


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"network": "TRON"}, b"USDT can only be sent on TON or Polygon"),
        ({"network": "ETHEREUM"}, b"USDT can only be sent on TON or Polygon"),
        ({"network": "TON"}, b"This is a Polygon address"),
        ({"destination": ton_address()}, b"This is a TON address"),
        ({"destination": "not-an-address"}, b"Enter a valid Polygon address"),
        ({"currency": "USD"}, b"Only USDT can be sent or received"),
        ({"confirm_network": ""}, b"Confirm the recipient accepts USDT"),
    ],
)
def test_external_form_rejects_bad_requests(client, users, overrides, message):
    sender, _ = users
    client.force_login(sender)

    response = client.post(reverse("wallet:external_transfer"), external_payload(**overrides))

    assert response.status_code == 200
    assert response.context["assessment"] is None
    assert message in response.content


def test_external_page_shows_network_details_and_warning(client, users):
    sender, _ = users
    client.force_login(sender)

    response = client.get(reverse("wallet:external_transfer"))

    for network in WALLET_NETWORKS.values():
        assert network.address_format.encode() in response.content
        assert network.fee_estimate.encode() in response.content
    assert b"can be lost" in response.content
    assert b"TRON" not in response.content


def test_assessment_blocks_unsupported_network_token_contract_and_overdraft():
    with pytest.raises(ValidationError, match="TON or Polygon"):
        assess_external_transaction(network="TRON", destination="T" * 34, amount=Decimal("1"))
    for network in WALLET_NETWORKS.values():
        result = assess_external_transaction(network=network.code, destination=network.token_contract, amount=Decimal("1"))
        assert result["status"] == "BLOCKED"
        assert any(item["title"] == "Token contract address" for item in result["findings"])

    result = assess_external_transaction(network="POLYGON", destination=POLYGON_ADDRESS, amount=Decimal("2"), available_minor=199)

    assert result["status"] == "BLOCKED"
    assert any(item["title"] == "Insufficient balance" for item in result["findings"])


def test_polygon_watchlist_ignores_address_case():
    RiskAddress.objects.create(network="POLYGON", address=POLYGON_ADDRESS.lower(), reason="Known scam.")

    result = assess_external_transaction(network="POLYGON", destination=POLYGON_ADDRESS, amount=Decimal("1"))

    assert result["status"] == "BLOCKED"


# Internal transfers


def test_internal_transfer_web_flow_is_free_and_needs_password(client, users):
    sender, recipient = users
    client.force_login(sender)
    client.post(reverse("wallet:transfer_new"), {"recipient_key": recipient.transfer_key, "amount": "25.00"})

    response = client.post(reverse("wallet:transfer_confirm"), {"password": "wrong-password"})
    assert response.status_code == 200
    assert balance(sender) == 10_000

    response = client.post(reverse("wallet:transfer_confirm"), {"password": PASSWORD})
    assert response.url == reverse("dashboard")
    assert balance(sender) == 7_500
    assert balance(recipient) == 2_500


def test_confirming_twice_posts_once(client, users):
    sender, recipient = users
    client.force_login(sender)
    client.post(reverse("wallet:transfer_new"), {"recipient_key": recipient.transfer_key, "amount": "10.00"})
    session = client.session
    draft = dict(session["transfer_draft"])

    client.post(reverse("wallet:transfer_confirm"), {"password": PASSWORD})
    session = client.session
    session["transfer_draft"] = draft
    session.save()
    client.post(reverse("wallet:transfer_confirm"), {"password": PASSWORD})

    assert Transfer.objects.count() == 1
    assert balance(sender) == 9_000


def test_transfer_form_rejects_self_transfer_and_overdraft(client, users):
    sender, recipient = users
    client.force_login(sender)

    own_key = client.post(reverse("wallet:transfer_new"), {"recipient_key": sender.transfer_key, "amount": "1.00"})
    too_much = client.post(reverse("wallet:transfer_new"), {"recipient_key": recipient.transfer_key, "amount": "100.01"})

    assert b"Choose another registered user" in own_key.content
    assert b"more than your available USDT" in too_much.content
    assert "transfer_draft" not in client.session


def test_service_rejects_self_transfer_and_reserved_funds(users):
    sender, recipient = users
    with pytest.raises(ValidationError, match="must differ"):
        send(sender, sender, 100, "self")
    fund(sender, 10_000, reserved_minor=9_950)
    with pytest.raises(ValidationError, match="Insufficient"):
        send(sender, recipient, 51, "reserved")

    assert send(sender, recipient, 50, "available").amount_minor == 50


def _run_together(count, action):
    barrier = Barrier(count)

    def attempt(index):
        close_old_connections()
        try:
            barrier.wait(timeout=5)
            action(index)
            return "posted"
        except (ValidationError, PermissionDenied):
            return "rejected"
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=count) as pool:
        return sorted(pool.map(attempt, range(count)))


def test_concurrent_transfers_cannot_double_spend(users):
    sender, recipient = users

    results = _run_together(4, lambda index: send(sender, recipient, 6_000, f"spend-{index}"))

    assert results == ["posted", "rejected", "rejected", "rejected"]
    assert balance(sender) == 4_000
    assert balance(recipient) == 6_000


def test_concurrent_retries_with_one_key_post_once(users):
    sender, recipient = users

    results = _run_together(4, lambda index: send(sender, recipient, 1_000, "same-key"))

    assert results == ["posted"] * 4
    assert Transfer.objects.count() == 1
    assert balance(sender) == 9_000


def test_opposite_transfers_do_not_deadlock(users):
    sender, recipient = users
    fund(recipient, 10_000)

    def action(index):
        if index % 2:
            send(sender, recipient, 100, f"forward-{index}")
        else:
            send(recipient, sender, 100, f"back-{index}")

    assert _run_together(4, action) == ["posted"] * 4
    assert balance(sender) + balance(recipient) == 20_000


# USD conversion


def test_conversion_moves_available_usd_once_and_keeps_reserve(users):
    sender, _ = users
    fund(sender, 0)
    fund(sender, 5_000, currency="USD", reserved_minor=1_000)
    fund(sender, 7_000, currency="BDT")

    assert convert_usd_to_usdt(owner=sender) == 4_000
    assert convert_usd_to_usdt(owner=sender) == 0

    assert balance(sender) == 4_000
    assert balance(sender, "USD") == 1_000
    assert balance(sender, "BDT") == 7_000
    posting = LedgerTransaction.objects.get(transaction_type=CONVERSION_TRANSACTION_TYPE)
    assert posting.entries.count() == 2
    posting.refresh_from_db()
    assert posting.sealed


def test_conversion_can_run_again_after_reserve_is_released(users):
    sender, _ = users
    fund(sender, 0)
    fund(sender, 5_000, currency="USD", reserved_minor=1_000)
    convert_usd_to_usdt(owner=sender)
    WalletAccount.objects.filter(owner=sender, currency="USD").update(reserved_minor=0)

    assert convert_usd_to_usdt(owner=sender) == 1_000
    assert balance(sender) == 5_000
    assert balance(sender, "USD") == 0


def test_conversion_command_is_a_dry_run_by_default(users, capsys):
    sender, _ = users
    fund(sender, 0)
    fund(sender, 1_234, currency="USD")

    call_command("convert_usd_to_usdt")
    assert "Would convert 12.34 USD to USDT across 1 wallet(s)." in capsys.readouterr().out
    assert balance(sender) == 0

    call_command("convert_usd_to_usdt", "--apply")
    assert "Converted 12.34 USD to USDT across 1 wallet(s)." in capsys.readouterr().out
    assert balance(sender) == 1_234
    assert balance(sender, "USD") == 0


def test_reconcile_accepts_conversion_postings(users):
    sender, _ = users
    fund(sender, 0)
    fund(sender, 1_000, currency="USD")
    convert_usd_to_usdt(owner=sender)

    # The USD test balance was not created through the ledger, so only this check can fail.
    with pytest.raises(CommandError) as failure:
        call_command("reconcile_ledger")

    assert "'unbalanced_postings': 0" in str(failure.value)
    assert "'currency_mismatches': 0" in str(failure.value)


def _post_entries(kind, key, debit, credit, debit_amount=100, credit_amount=100):
    with transaction.atomic():
        posting = LedgerTransaction.objects.create(transaction_type=kind, idempotency_key=key)
        LedgerEntry.objects.create(transaction=posting, account=debit, direction="DEBIT", amount_minor=debit_amount, currency=debit.currency)
        LedgerEntry.objects.create(transaction=posting, account=credit, direction="CREDIT", amount_minor=credit_amount, currency=credit.currency)


def test_database_limits_cross_currency_postings(users):
    sender, recipient = users
    usd = fund(sender, 1_000, currency="USD")
    own_usdt = WalletAccount.objects.get(owner=sender, currency="USDT")
    other_usdt = WalletAccount.objects.get(owner=recipient, currency="USDT")

    with pytest.raises(IntegrityError, match="must balance"):
        _post_entries("TRANSFER", "wrong-type", usd, own_usdt)
    with pytest.raises(IntegrityError, match="must balance"):
        _post_entries(CONVERSION_TRANSACTION_TYPE, "other-owner", usd, other_usdt)
    with pytest.raises(IntegrityError, match="must balance"):
        _post_entries(CONVERSION_TRANSACTION_TYPE, "wrong-rate", usd, own_usdt, credit_amount=99)
    with pytest.raises(IntegrityError, match="must balance"):
        _post_entries(CONVERSION_TRANSACTION_TYPE, "wrong-way", own_usdt, usd)
