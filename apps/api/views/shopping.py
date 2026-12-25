"""Catalog search and immutable purchase proposals. Checkout stays off, as on the web."""

from django.http import Http404

from apps.shopping.forms import CatalogSearchForm, QuantityForm
from apps.shopping.models import CatalogItem, Proposal
from apps.shopping.services import approve_proposal, create_proposal, search_catalog

from ..http import api_view, form_data, iso, json_response, money, paginate, parse_json, raise_form_errors


def serialize_item(item):
    return {
        "id": item.pk,
        "sku": item.sku,
        "seller": item.seller,
        "title": item.title,
        "variant": item.variant,
        "price": money(item.price_minor, item.currency),
        "in_stock": item.in_stock,
        "observed_at": iso(item.observed_at),
        "source_url": item.source_url,
    }


def serialize_proposal(item):
    snapshot = item.snapshot or {}
    currency = snapshot.get("currency", "")
    return {
        "id": str(item.pk),
        "status": item.status,
        "title": snapshot.get("title", ""),
        "seller": snapshot.get("seller", ""),
        "variant": snapshot.get("variant", ""),
        "quantity": snapshot.get("quantity"),
        "unit_price": money(snapshot.get("price_minor", 0), currency),
        "total": money(snapshot.get("total_minor", 0), currency),
        "observed_at": snapshot.get("observed_at"),
        "fingerprint": item.fingerprint,
        "expires_at": iso(item.expires_at),
        "approved_at": iso(item.approved_at),
        # Checkout needs a production payment processor; until then approval is the last step.
        "checkout_available": False,
    }


@api_view(["GET"])
def search(request):
    form = CatalogSearchForm(request.GET)
    if not form.is_valid():
        raise_form_errors(form)
    items = search_catalog(query=form.cleaned_data["query"], currency=form.cleaned_data["currency"] or None)
    return json_response(paginate(request, items, serialize_item))


@api_view(["POST"])
def propose(request, item_id):
    item = CatalogItem.objects.filter(pk=item_id).first()
    if item is None:
        raise Http404
    form = QuantityForm(form_data(parse_json(request), ("quantity",)) or {"quantity": "1"})
    if not form.is_valid():
        raise_form_errors(form)
    proposal = create_proposal(owner=request.user, item=item, quantity=form.cleaned_data["quantity"])
    return json_response({"proposal": serialize_proposal(proposal)}, status=201)


@api_view(["GET"])
def proposals(request):
    items = Proposal.objects.filter(owner=request.user).order_by("-created_at")
    return json_response(paginate(request, items, serialize_proposal))


def _proposal(user, proposal_id):
    item = Proposal.objects.filter(pk=proposal_id, owner=user).first()
    if item is None:
        raise Http404
    return item


@api_view(["GET"])
def proposal(request, proposal_id):
    return json_response({"proposal": serialize_proposal(_proposal(request.user, proposal_id))})


@api_view(["POST"])
def approve(request, proposal_id):
    _proposal(request.user, proposal_id)
    fingerprint = str(parse_json(request).get("fingerprint", ""))
    item = approve_proposal(proposal_id=proposal_id, actor=request.user, fingerprint=fingerprint)
    return json_response({"proposal": serialize_proposal(item)})
