import hashlib
import json
from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_event
from security.authorization import require_activity_access

from .models import CatalogItem, MockOrder, Proposal


def _fingerprint(snapshot):
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


def search_catalog(*, query="", currency=None):
    items = CatalogItem.objects.filter(in_stock=True)
    if query:
        items = items.filter(title__icontains=query)
    if currency:
        items = items.filter(currency=currency)
    return items.order_by("price_minor", "sku")


def create_proposal(*, owner, item, quantity=1):
    require_activity_access(owner, verified_email=True)
    if not owner.is_verified:
        raise PermissionDenied("Email verification is required.")
    item = CatalogItem.objects.get(pk=item.pk)
    if type(quantity) is not int or not 0 < quantity <= 100 or not item.in_stock:
        raise ValidationError("An available item and positive quantity are required.")
    snapshot = {
        "currency": item.currency,
        "item_id": item.id,
        "observed_at": item.observed_at.isoformat(),
        "price_minor": item.price_minor,
        "quantity": quantity,
        "seller": item.seller,
        "sku": item.sku,
        "title": item.title,
        "total_minor": item.price_minor * quantity,
        "variant": item.variant,
        "source_url": item.source_url,
        "checkout_supported": item.checkout_supported,
    }
    return Proposal.objects.create(
        owner=owner,
        snapshot=snapshot,
        fingerprint=_fingerprint(snapshot),
        expires_at=timezone.now() + timedelta(minutes=30),
    )


@transaction.atomic
def approve_proposal(*, proposal_id, actor, fingerprint):
    require_activity_access(actor, verified_email=True)
    proposal = Proposal.objects.select_for_update().get(pk=proposal_id)
    if proposal.owner != actor:
        raise PermissionDenied("Only the proposal owner can approve it.")
    if proposal.status != Proposal.Status.PENDING or proposal.expires_at <= timezone.now():
        raise ValidationError("Proposal cannot be approved.")
    if fingerprint != proposal.fingerprint or _fingerprint(proposal.snapshot) != proposal.fingerprint:
        raise ValidationError("Proposal terms changed.")
    proposal.status = Proposal.Status.APPROVED
    proposal.approved_at = timezone.now()
    proposal.save(update_fields=("status", "approved_at"))
    return proposal


@transaction.atomic
def checkout(*, proposal_id, actor):
    require_activity_access(actor, verified_email=True)
    proposal = Proposal.objects.select_for_update().get(pk=proposal_id)
    if proposal.owner != actor:
        raise PermissionDenied("Only the proposal owner can check out.")
    existing = MockOrder.objects.filter(proposal=proposal).first()
    if existing:
        return existing
    if proposal.status != Proposal.Status.APPROVED or proposal.expires_at <= timezone.now() or _fingerprint(proposal.snapshot) != proposal.fingerprint:
        raise ValidationError("A valid approval is required.")
    supported = proposal.snapshot.get("checkout_supported", True)
    order = MockOrder.objects.create(
        proposal=proposal,
        confirmation=f"MOCK-{str(proposal.id)[:12].upper()}",
        provider_state=MockOrder.ProviderState.COMPLETED if supported else MockOrder.ProviderState.DIRECT_LINK,
        direct_url="" if supported else proposal.snapshot.get("source_url", ""),
        receipt={"simulated": True, "charged": False},
    )
    proposal.status = Proposal.Status.CONSUMED
    proposal.save(update_fields=("status",))
    record_event(actor=actor, action="mock_order.created", obj=order, outcome=order.provider_state)
    return order
