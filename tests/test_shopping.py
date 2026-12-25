import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.accounts.models import User
from apps.shopping.models import CatalogItem, MockOrder
from apps.shopping.services import approve_proposal, checkout, create_proposal
from apps.wallet.models import LedgerEntry


@pytest.mark.django_db
def test_approved_snapshot_creates_one_mock_order():
    user = User.objects.create_user(email="buyer@example.com", password="password", is_verified=True)
    item = CatalogItem.objects.create(sku="USD-1", seller="Mock Shop", title="Keyboard", price_minor=5000, currency="USD", observed_at=timezone.now())
    proposal = create_proposal(owner=user, item=item, quantity=2)
    approve_proposal(proposal_id=proposal.id, actor=user, fingerprint=proposal.fingerprint)
    first = checkout(proposal_id=proposal.id, actor=user)
    second = checkout(proposal_id=proposal.id, actor=user)
    assert first == second


@pytest.mark.django_db
def test_tampered_proposal_fails_closed():
    user = User.objects.create_user(email="buyer@example.com", password="password", is_verified=True)
    item = CatalogItem.objects.create(sku="BDT-1", seller="Mock Shop", title="Mouse", price_minor=1000, currency="USD", observed_at=timezone.now())
    proposal = create_proposal(owner=user, item=item)
    proposal.snapshot["total_minor"] = 1
    proposal.save(update_fields=("snapshot",))
    with pytest.raises(ValidationError):
        approve_proposal(proposal_id=proposal.id, actor=user, fingerprint=proposal.fingerprint)


@pytest.mark.django_db
def test_unsupported_checkout_returns_direct_link_without_ledger_entry():
    user = User.objects.create_user(email="link@example.com", password="Safe-pass-9", is_verified=True)
    item = CatalogItem.objects.create(
        sku="LINK-1",
        seller="External seller",
        title="External item",
        price_minor=2500,
        currency="USD",
        observed_at=timezone.now(),
        source_url="https://example.com/item",
        checkout_supported=False,
    )
    proposal = create_proposal(owner=user, item=item)
    approve_proposal(proposal_id=proposal.id, actor=user, fingerprint=proposal.fingerprint)

    order = checkout(proposal_id=proposal.id, actor=user)

    assert order.provider_state == MockOrder.ProviderState.DIRECT_LINK
    assert order.direct_url == "https://example.com/item"
    assert not LedgerEntry.objects.exists()
