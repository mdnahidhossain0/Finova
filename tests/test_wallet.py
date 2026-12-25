import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError

from apps.wallet.models import LedgerEntry, WalletAccount
from apps.wallet.services import ensure_wallets, post_transfer, transfer_limit_status


pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def users():
    user_model = get_user_model()
    sender = user_model.objects.create_user(email="sender@example.com", password="test", is_verified=True)
    recipient = user_model.objects.create_user(email="recipient@example.com", password="test", is_verified=True)
    ensure_wallets(sender)
    ensure_wallets(recipient)
    wallet = WalletAccount.objects.get(owner=sender, currency="USDT")
    wallet.balance_minor = 10_000
    wallet.save(update_fields=["balance_minor"])
    return sender, recipient


def test_transfer_posts_balanced_entries_once(users):
    sender, recipient = users
    transfer = post_transfer(
        sender=sender,
        recipient=recipient,
        amount_minor=2_500,
        currency="USDT",
        idempotency_key="request-1",
    )
    repeated = post_transfer(
        sender=sender,
        recipient=recipient,
        amount_minor=2_500,
        currency="USDT",
        idempotency_key="request-1",
    )

    assert repeated.pk == transfer.pk
    entries = LedgerEntry.objects.filter(transaction=transfer.ledger_transaction)
    assert entries.count() == 2
    assert sum(e.amount_minor for e in entries if e.direction == "DEBIT") == 2_500
    assert sum(e.amount_minor for e in entries if e.direction == "CREDIT") == 2_500
    assert WalletAccount.objects.get(owner=sender, currency="USDT").balance_minor == 7_500
    assert WalletAccount.objects.get(owner=recipient, currency="USDT").balance_minor == 2_500


def test_transfer_rejects_insufficient_funds(users):
    sender, recipient = users
    with pytest.raises(ValidationError, match="Insufficient"):
        post_transfer(
            sender=sender,
            recipient=recipient,
            amount_minor=10_001,
            currency="USDT",
            idempotency_key="too-much",
        )
    assert LedgerEntry.objects.count() == 0


def test_unverified_sender_cannot_transfer(users):
    sender, recipient = users
    sender.is_verified = False
    sender.save(update_fields=["is_verified"])
    with pytest.raises(PermissionDenied):
        post_transfer(
            sender=sender,
            recipient=recipient,
            amount_minor=100,
            currency="USDT",
            idempotency_key="unverified",
        )


def test_high_value_transfer_requires_step_up(users):
    sender, recipient = users
    wallet = WalletAccount.objects.get(owner=sender, currency="USDT")
    wallet.balance_minor = 30_000
    wallet.save(update_fields=["balance_minor"])
    with pytest.raises(PermissionDenied, match="password verification"):
        post_transfer(
            sender=sender,
            recipient=recipient,
            amount_minor=25_000,
            currency="USDT",
            idempotency_key="step-up",
        )
    transfer = post_transfer(
        sender=sender,
        recipient=recipient,
        amount_minor=25_000,
        currency="USDT",
        idempotency_key="step-up",
        step_up_verified=True,
    )
    assert transfer.amount_minor == 25_000


def test_transfer_limit_status_and_enforcement_use_posted_transfers(users):
    sender, recipient = users
    wallet = WalletAccount.objects.get(owner=sender, currency="USDT")
    wallet.balance_minor = 200_000
    wallet.save(update_fields=["balance_minor"])
    post_transfer(
        sender=sender,
        recipient=recipient,
        amount_minor=90_000,
        currency="USDT",
        idempotency_key="within-daily-limit",
        step_up_verified=True,
    )

    status = transfer_limit_status(sender)["USDT"]
    assert status == {
        "currency": "USDT",
        "daily_limit_minor": 100_000,
        "sent_minor": 90_000,
        "remaining_minor": 10_000,
    }
    with pytest.raises(ValidationError, match="Daily transfer limit exceeded"):
        post_transfer(
            sender=sender,
            recipient=recipient,
            amount_minor=10_001,
            currency="USDT",
            idempotency_key="over-remaining-limit",
        )


def test_superuser_bypasses_daily_transfer_limit(users):
    sender, recipient = users
    sender.is_superuser = True
    sender.save(update_fields=["is_superuser"])
    wallet = WalletAccount.objects.get(owner=sender, currency="USDT")
    wallet.balance_minor = 200_000
    wallet.save(update_fields=["balance_minor"])

    transfer = post_transfer(
        sender=sender,
        recipient=recipient,
        amount_minor=100_001,
        currency="USDT",
        idempotency_key="superuser-over-limit",
        step_up_verified=True,
    )

    assert transfer.amount_minor == 100_001
    assert transfer_limit_status(sender)["USDT"]["daily_limit_minor"] is None
    assert transfer_limit_status(sender)["USDT"]["remaining_minor"] is None
