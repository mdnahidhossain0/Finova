from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from apps.wallet.custody import deposit_address_for
from apps.wallet.fireblocks import FireblocksError, ready_networks
from apps.wallet.models import ChainDeposit, DepositAddress
from apps.wallet.networks import FEE_ESTIMATES_CHECKED, WALLET_NETWORKS

from .forms import MoneyRequestForm
from .models import MoneyRequest
from .services import cancel_request, create_request, respond


@login_required
def index(request):
    return redirect("dashboard")


@login_required
def receive(request):
    return render(request, "money_requests/receive.html", {"custody_enabled": bool(ready_networks())})


@login_required
def deposit(request):
    if request.method == "POST":
        network = request.POST.get("network", "")
        try:
            if network not in WALLET_NETWORKS:
                raise ValidationError("USDT can only be received on TON or Polygon.")
            deposit_address_for(request.user, network)
        except (PermissionDenied, ValidationError) as exc:
            messages.error(request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc))
        except FireblocksError:
            messages.error(request, "The deposit address could not be created. Try again shortly.")
        return redirect("money_requests:deposit")
    ready = ready_networks()
    addresses = {item.network: item for item in DepositAddress.objects.filter(owner=request.user)}
    return render(
        request,
        "money_requests/deposit.html",
        {
            "networks": [
                {"info": network, "ready": network.code in ready, "address": addresses.get(network.code)}
                for network in WALLET_NETWORKS.values()
            ],
            "custody_enabled": bool(ready),
            "deposits": ChainDeposit.objects.filter(owner=request.user).order_by("-created_at")[:5],
            "minimum_deposit": f"{settings.CUSTODY_MIN_DEPOSIT_MINOR / 100:.2f}",
            "fees_checked": FEE_ESTIMATES_CHECKED,
        },
    )


@login_required
def create(request):
    form = MoneyRequestForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            item = create_request(requester=request.user, payer=form.payer, amount_minor=form.amount_minor, currency=form.cleaned_data["currency"], note=form.cleaned_data["note"])
        except (PermissionDenied, ValidationError) as exc:
            form.add_error(None, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc))
        else:
            messages.success(request, "Money request sent.")
            return redirect("money_requests:detail", request_id=item.pk)
    return render(request, "money_requests/form.html", {"form": form})


@login_required
def detail(request, request_id):
    item = get_object_or_404(MoneyRequest.objects.select_related("requester", "payer", "transfer"), Q(requester=request.user) | Q(payer=request.user), pk=request_id)
    return render(request, "money_requests/detail.html", {"item": item})


@login_required
def respond_view(request, request_id, decision):
    if request.method != "POST":
        raise PermissionDenied("Use the confirmation action.")
    try:
        if decision not in ("accept", "decline"):
            raise ValidationError("Choose accept or decline.")
        accept = decision == "accept"
        password = request.POST.get("password", "")
        if accept and not request.user.check_password(password):
            raise PermissionDenied("Confirm acceptance with your current password.")
        respond(request_id=request_id, actor=request.user, accept=accept, step_up_verified=accept)
        messages.success(request, "Money request updated.")
    except (PermissionDenied, ValidationError) as exc:
        messages.error(request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc))
    return redirect("money_requests:detail", request_id=request_id)


@login_required
def cancel(request, request_id):
    if request.method != "POST":
        raise PermissionDenied("Use the cancellation action.")
    try:
        cancel_request(request_id=request_id, actor=request.user)
        messages.success(request, "Money request cancelled.")
    except (PermissionDenied, ValidationError) as exc:
        messages.error(request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc))
    return redirect("money_requests:detail", request_id=request_id)
