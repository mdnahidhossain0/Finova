from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render

from .forms import CatalogSearchForm, QuantityForm
from .models import CatalogItem, Proposal
from .services import approve_proposal, create_proposal, search_catalog


@login_required
def search(request):
    form = CatalogSearchForm(request.GET or None)
    items = CatalogItem.objects.none()
    if form.is_valid():
        items = search_catalog(query=form.cleaned_data["query"], currency=form.cleaned_data["currency"] or None)
    return render(request, "shopping/search.html", {"form": form, "items": items})


@login_required
def proposal_create(request, item_id):
    if request.method != "POST":
        raise PermissionDenied("Use the proposal action.")
    form = QuantityForm(request.POST)
    item = get_object_or_404(CatalogItem, pk=item_id)
    if form.is_valid():
        proposal = create_proposal(owner=request.user, item=item, quantity=form.cleaned_data["quantity"])
        return redirect("shopping:proposal_detail", proposal_id=proposal.pk)
    messages.error(request, "Enter a valid quantity.")
    return redirect("shopping:search")


@login_required
def proposal_detail(request, proposal_id):
    proposal = get_object_or_404(Proposal, pk=proposal_id, owner=request.user)
    return render(request, "shopping/proposal.html", {"proposal": proposal})


@login_required
def proposal_approve(request, proposal_id):
    if request.method != "POST":
        raise PermissionDenied("Use the approval action.")
    try:
        approve_proposal(proposal_id=proposal_id, actor=request.user, fingerprint=request.POST.get("fingerprint", ""))
        messages.success(request, "Exact proposal terms approved.")
    except (PermissionDenied, ValidationError) as exc:
        messages.error(request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc))
    return redirect("shopping:proposal_detail", proposal_id=proposal_id)

