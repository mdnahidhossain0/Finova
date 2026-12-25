import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from apps.shopping.models import CatalogItem, Proposal
from apps.wallet.models import WalletAccount
from apps.wallet.services import ensure_wallets


pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def users():
    model = get_user_model()
    requester = model.objects.create_user(email="requester@example.com", password="Request-pass-9", is_verified=True)
    payer = model.objects.create_user(email="payer@example.com", password="Request-pass-9", is_verified=True)
    ensure_wallets(requester)
    ensure_wallets(payer)
    account = WalletAccount.objects.get(owner=payer, currency="USDT")
    account.balance_minor = 10_000
    account.save(update_fields=["balance_minor"])
    return requester, payer


def test_money_request_web_flow(client, users):
    requester, payer = users
    client.force_login(requester)
    response = client.post(reverse("money_requests:create"), {"payer_key": payer.profile.transfer_key, "amount": "10.00", "note": "Lunch"})
    assert response.status_code == 302

    client.force_login(payer)
    response = client.get(reverse("money_requests:index"))
    assert response.status_code == 302
    assert response.url == reverse("dashboard")
    response = client.get(reverse("dashboard"))
    assert b"Lunch" in response.content
    assert requester.email.encode() not in response.content
    assert payer.email.encode() not in response.content
    assert requester.public_name.encode() in response.content


def test_receive_hub_offers_deposit_and_payment_request(client, users):
    requester, _ = users
    client.force_login(requester)

    response = client.get(reverse("money_requests:receive"))

    assert response.status_code == 200
    assert reverse("money_requests:deposit").encode() in response.content
    assert reverse("money_requests:create").encode() in response.content
    assert b"Deposit USDT" in response.content
    assert b"Payment request" in response.content


def test_deposit_page_lists_supported_networks_without_fake_address(client, users):
    requester, _ = users
    client.force_login(requester)

    response = client.get(reverse("money_requests:deposit"))

    assert response.status_code == 200
    assert b"USDT Jetton" in response.content
    assert b"Polygon" in response.content
    assert b"TRC-20" not in response.content
    assert b"Deposit addresses are not active yet" in response.content
    assert b"QR code" in response.content
    assert b"Address pending custody setup" in response.content
    assert b"wrong network can be lost" in response.content


def test_shopping_proposal_approval_stops_before_unconfigured_checkout(client, users):
    owner, _ = users
    item = CatalogItem.objects.create(sku="DEMO-1", seller="Demo seller", title="Secure headphones", price_minor=4500, currency="USD", observed_at=timezone.now())
    client.force_login(owner)

    response = client.post(reverse("shopping:proposal_create", args=[item.pk]), {"quantity": 1})
    proposal = Proposal.objects.get(owner=owner)
    assert response.url == reverse("shopping:proposal_detail", args=[proposal.pk])

    response = client.post(reverse("shopping:proposal_approve", args=[proposal.pk]), {"fingerprint": proposal.fingerprint}, follow=True)
    proposal.refresh_from_db()
    assert proposal.status == Proposal.Status.APPROVED
    assert b"Checkout is unavailable until a production payment processor is configured" in response.content
