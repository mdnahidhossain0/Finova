from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from apps.wallet.intelligence import analyze_affordability, assess_external_transaction, build_portfolio
from apps.wallet.models import RiskAddress, WalletAccount
from apps.wallet.services import ensure_wallets, post_transfer


pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def users():
    model = get_user_model()
    sender = model.objects.create_user(email="sender@example.com", password="Transfer-pass-9", is_verified=True)
    recipient = model.objects.create_user(email="recipient@example.com", password="Transfer-pass-9", is_verified=True)
    ensure_wallets(sender)
    ensure_wallets(recipient)
    account = WalletAccount.objects.get(owner=sender, currency="USDT")
    account.balance_minor = 10_000
    account.save(update_fields=["balance_minor"])
    return sender, recipient


def test_ledger_is_owner_scoped(client, users):
    sender, recipient = users
    client.force_login(sender)
    response = client.get(reverse("wallet:ledger"))
    assert response.status_code == 200
    assert b"Ledger history" in response.content
    assert recipient.email.encode() not in response.content


def test_legacy_wallet_url_redirects_to_dashboard(client, users):
    sender, _ = users
    client.force_login(sender)

    response = client.get(reverse("wallet:index"))

    assert response.status_code == 302
    assert response.url == reverse("dashboard")


def test_ledger_requires_login(client):
    response = client.get(reverse("wallet:ledger"))

    assert response.status_code == 302


def test_send_hub_offers_internal_and_external_paths(client, users):
    sender, _ = users
    client.force_login(sender)

    response = client.get(reverse("wallet:send"))

    assert response.status_code == 200
    assert reverse("wallet:transfer_new").encode() in response.content
    assert reverse("wallet:external_transfer").encode() in response.content
    assert b"Internal" in response.content
    assert b"External" in response.content


def test_external_transfer_page_lists_ton_and_polygon_without_accepting_funds(client, users):
    sender, _ = users
    client.force_login(sender)

    response = client.get(reverse("wallet:external_transfer"))

    assert response.status_code == 200
    assert b"USDT Jetton" in response.content
    assert b"USDT (USDT0) ERC-20" in response.content
    assert b"TRC-20" not in response.content
    assert b"External sending is not active yet" in response.content
    assert b"Review transfer" not in response.content


def test_asset_intelligence_is_owner_scoped_and_explains_affordability(client, users):
    sender, _ = users
    account = WalletAccount.objects.get(owner=sender, currency="USDT")
    account.reserved_minor = 2_000
    account.save(update_fields=["reserved_minor"])
    client.force_login(sender)

    response = client.post(reverse("wallet:intelligence"), {"amount": "75.00", "currency": "USDT"})

    assert response.status_code == 200
    assert b"Portfolio overview" in response.content
    assert b"100.00 USDT" in response.content
    assert b"80.00 USDT" in response.content
    assert b"Affordable" in response.content
    assert b"5.00 USDT" in response.content
    assert b"20.00 USDT is reserved" in response.content


def test_affordability_never_combines_currencies(users):
    sender, _ = users
    wallets = ensure_wallets(sender)

    portfolio, insights = build_portfolio(wallets)
    result = analyze_affordability(user=sender, amount_minor=10_001, currency="USDT")

    assert [row["currency"] for row in portfolio] == ["USDT"]
    assert any("USDT wallet" == item["title"] for item in insights)
    assert result["affordable"] is False
    assert result["available"] == "100.00 USDT"


def test_screening_blocks_known_and_malformed_addresses_with_explanations():
    suspicious = "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed"
    RiskAddress.objects.create(
        network=RiskAddress.Network.POLYGON,
        address=suspicious,
        risk_level=RiskAddress.RiskLevel.HIGH,
        reason="Confirmed fraud-cluster attribution.",
        source="Internal review",
    )

    blocked = assess_external_transaction(network="POLYGON", destination=suspicious.lower(), amount=Decimal("25"))
    malformed = assess_external_transaction(network="TON", destination="not-a-ton-address", amount=Decimal("1"))

    assert blocked["status"] == "BLOCKED"
    assert blocked["risk_score"] >= 95
    assert blocked["recommendation_title"] == "Stop this transfer"
    assert any(item["title"] == "High-risk address match" for item in blocked["findings"])
    assert malformed["status"] == "BLOCKED"
    assert any(item["title"] == "Invalid destination format" for item in malformed["findings"])


def test_asset_intelligence_calendar_shows_sent_and_received_activity(client, users):
    sender, recipient = users
    post_transfer(sender=sender, recipient=recipient, amount_minor=500, currency="USDT", idempotency_key="calendar-transfer")
    client.force_login(sender)

    response = client.get(reverse("wallet:intelligence"), {"month": timezone.localdate().strftime("%Y-%m")})

    assert response.status_code == 200
    assert b"Money calendar" in response.content
    assert b"Sent" in response.content
    assert b"5.00 USDT" in response.content


def test_transfer_requires_review_and_password_confirmation(client, users):
    sender, recipient = users
    client.force_login(sender)
    response = client.post(
        reverse("wallet:transfer_new"),
        {"recipient_key": recipient.profile.transfer_key, "amount": "25.00", "currency": "USDT"},
    )
    assert response.status_code == 302
    assert response.url == reverse("wallet:transfer_confirm")

    response = client.post(reverse("wallet:transfer_confirm"), {"password": "Transfer-pass-9"})
    assert response.status_code == 302
    assert response.url == reverse("dashboard")
    assert WalletAccount.objects.get(owner=sender, currency="USDT").balance_minor == 7_500
    assert WalletAccount.objects.get(owner=recipient, currency="USDT").balance_minor == 2_500


def test_transfer_page_shows_each_limit_and_user_remaining_allowance(client, users):
    sender, recipient = users
    post_transfer(
        sender=sender,
        recipient=recipient,
        amount_minor=2_500,
        currency="USDT",
        idempotency_key="prior-transfer",
    )
    other = get_user_model().objects.create_user(
        email="other@example.com", password="Transfer-pass-9", is_verified=True
    )
    ensure_wallets(other)
    other_wallet = WalletAccount.objects.get(owner=other, currency="USDT")
    other_wallet.balance_minor = 2_000
    other_wallet.save(update_fields=["balance_minor"])
    post_transfer(
        sender=other,
        recipient=recipient,
        amount_minor=1_000,
        currency="USDT",
        idempotency_key="other-user-transfer",
    )

    client.force_login(sender)
    response = client.get(reverse("wallet:transfer_new"))

    assert response.status_code == 200
    assert response.context["transfer_limits"] == [
        {"currency": "USDT", "daily_limit": "1,000.00 USDT", "sent": "25.00 USDT", "remaining": "975.00 USDT"},
    ]
    assert b"current password is required for every transfer" in response.content


def test_transfer_confirmation_shows_selected_currency_limit_status(client, users):
    sender, recipient = users
    post_transfer(
        sender=sender,
        recipient=recipient,
        amount_minor=2_500,
        currency="USDT",
        idempotency_key="prior-confirmation-transfer",
    )
    client.force_login(sender)
    client.post(
        reverse("wallet:transfer_new"),
        {"recipient_key": recipient.profile.transfer_key, "amount": "10.00", "currency": "USDT"},
    )

    response = client.get(reverse("wallet:transfer_confirm"))

    assert response.status_code == 200
    assert response.context["transfer_limit"] == {
        "currency": "USDT",
        "daily_limit": "1,000.00 USDT",
        "sent": "25.00 USDT",
        "remaining": "975.00 USDT",
    }
    assert b"current password is required for every transfer" in response.content
    assert recipient.profile.transfer_key.encode() in response.content
    assert recipient.email.encode() not in response.content


def test_transfer_key_is_unique_and_email_is_not_accepted(client, users):
    sender, recipient = users
    client.force_login(sender)

    response = client.post(
        reverse("wallet:transfer_new"),
        {"recipient_key": recipient.email, "amount": "10.00", "currency": "USDT"},
    )

    assert response.status_code == 200
    assert b"No active account matches that transfer key" in response.content
    assert sender.profile.transfer_key != recipient.profile.transfer_key


def test_transfer_review_expires_after_ten_minutes(client, users):
    sender, recipient = users
    client.force_login(sender)
    session = client.session
    session["transfer_draft"] = {
        "recipient_id": recipient.pk,
        "recipient_name": recipient.public_name,
        "recipient_key": recipient.transfer_key,
        "amount_minor": 100,
        "amount": "1.00",
        "currency": "USDT",
        "idempotency_key": "expired-review",
        "created_at": (timezone.now() - timedelta(minutes=11)).isoformat(),
    }
    session.save()

    response = client.get(reverse("wallet:transfer_confirm"))

    assert response.status_code == 302
    assert response.url == reverse("wallet:transfer_new")
    assert "transfer_draft" not in client.session


def test_superuser_transfer_page_shows_no_daily_limit(client, users):
    sender, _ = users
    sender.is_superuser = True
    sender.save(update_fields=["is_superuser"])
    client.force_login(sender)

    response = client.get(reverse("wallet:transfer_new"))

    assert response.status_code == 200
    assert all(limit["daily_limit"] == "No daily limit" for limit in response.context["transfer_limits"])
    assert all(limit["remaining"] == "Unlimited" for limit in response.context["transfer_limits"])
