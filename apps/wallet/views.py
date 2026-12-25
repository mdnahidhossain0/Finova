import json
import logging
import uuid
from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.conf import settings
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .custody import FINAL_STATUSES, request_withdrawal, sync_transaction, withdrawal_fee_minor
from .forms import AffordabilityForm, ExternalTransferForm, TransferConfirmationForm, TransferForm
from .intelligence import analyze_affordability, assess_external_transaction, build_activity_calendar, build_portfolio
from .fireblocks import (
    FireblocksError,
    WebhookRejected,
    is_configured,
    ready_networks,
    verify_webhook,
)
from .models import ChainWithdrawal, LedgerEntry, Transfer
from .networks import FEE_ESTIMATES_CHECKED, WALLET_NETWORKS
from .services import WALLET_ASSET, ensure_wallets, legacy_wallets, post_transfer, transfer_limit_status


logger = logging.getLogger(__name__)


def _format_amount(amount_minor, currency):
    return f"{amount_minor // 100:,}.{amount_minor % 100:02d} {currency}"


def _available_minor(user):
    wallet = ensure_wallets(user)[0]
    return wallet.balance_minor - wallet.reserved_minor


def _display_limit(status):
    currency = status["currency"]
    return {
        "currency": currency,
        "daily_limit": (
            "No daily limit"
            if status["daily_limit_minor"] is None
            else _format_amount(status["daily_limit_minor"], currency)
        ),
        "sent": _format_amount(status["sent_minor"], currency),
        "remaining": (
            "Unlimited"
            if status["remaining_minor"] is None
            else _format_amount(status["remaining_minor"], currency)
        ),
    }


@login_required
def index(request):
    return redirect("dashboard")


@login_required
def ledger(request):
    entries = LedgerEntry.objects.filter(account__owner=request.user).select_related("transaction", "account").order_by("-created_at")
    page = Paginator(entries, 20).get_page(request.GET.get("page"))
    return render(request, "wallet/index.html", {"page": page})


@login_required
def send(request):
    return render(request, "wallet/send.html", {"custody_enabled": bool(ready_networks())})


@login_required
def external_transfer(request):
    available_minor = _available_minor(request.user)
    form = ExternalTransferForm(request.POST or None)
    assessment = None
    review = None
    fee_minor = withdrawal_fee_minor()
    if request.method == "POST" and form.is_valid():
        # This step only checks the destination. Funds move after password confirmation.
        network = form.cleaned_data["network"]
        custody_ready = is_configured(network)
        assessment = assess_external_transaction(
            network=network,
            destination=form.cleaned_data["destination"],
            amount=form.cleaned_data["amount"],
            available_minor=available_minor - fee_minor if custody_ready else available_minor,
        )
        amount_minor = int(form.cleaned_data["amount"] * 100)
        if custody_ready and amount_minor < settings.CUSTODY_MIN_WITHDRAWAL_MINOR:
            assessment = None
            minimum = _format_amount(settings.CUSTODY_MIN_WITHDRAWAL_MINOR, WALLET_ASSET)
            form.add_error("amount", f"The minimum withdrawal is {minimum}.")
        elif custody_ready and assessment["status"] == "PASS":
            request.session["withdrawal_draft"] = {
                "network": network,
                "destination": form.cleaned_data["destination"],
                "amount_minor": amount_minor,
                "idempotency_key": str(uuid.uuid4()),
                "created_at": timezone.now().isoformat(),
            }
            review = {
                "fee": _format_amount(fee_minor, WALLET_ASSET),
                "total": _format_amount(amount_minor + fee_minor, WALLET_ASSET),
                "form": TransferConfirmationForm(),
            }
    return render(
        request,
        "wallet/external_transfer.html",
        {
            "form": form,
            "assessment": assessment,
            "review": review,
            "available": _format_amount(available_minor, WALLET_ASSET),
            "networks": WALLET_NETWORKS.values(),
            "ready_networks": ready_networks(),
            "withdrawal_fee": _format_amount(fee_minor, WALLET_ASSET),
            "withdrawals": ChainWithdrawal.objects.filter(owner=request.user).order_by("-created_at")[:5],
            "fees_checked": FEE_ESTIMATES_CHECKED,
        },
    )


@login_required
@require_POST
def withdrawal_confirm(request):
    draft = request.session.get("withdrawal_draft")
    try:
        created_at = datetime.fromisoformat(draft["created_at"])
    except (KeyError, TypeError, ValueError):
        created_at = None
    if not created_at or created_at < timezone.now() - timedelta(minutes=10):
        request.session.pop("withdrawal_draft", None)
        messages.error(request, "Withdrawal review expired. Start again.")
        return redirect("wallet:external_transfer")
    form = TransferConfirmationForm(request.POST)
    if not form.is_valid() or not request.user.check_password(form.cleaned_data["password"]):
        messages.error(request, "Password is incorrect. Check the address again to continue.")
        return redirect("wallet:external_transfer")
    try:
        withdrawal = request_withdrawal(
            owner=request.user,
            network=draft["network"],
            destination=draft["destination"],
            amount_minor=draft["amount_minor"],
            idempotency_key=draft["idempotency_key"],
            step_up_verified=True,
        )
    except (ValidationError, PermissionDenied) as exc:
        messages.error(request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc))
        return redirect("wallet:external_transfer")
    request.session.pop("withdrawal_draft", None)
    messages.success(request, "Withdrawal requested.")
    return redirect("wallet:withdrawal_detail", withdrawal_id=withdrawal.pk)


@login_required
def withdrawal_detail(request, withdrawal_id):
    withdrawal = get_object_or_404(ChainWithdrawal, pk=withdrawal_id, owner=request.user)
    return render(
        request,
        "wallet/withdrawal_detail.html",
        {"withdrawal": withdrawal, "network": WALLET_NETWORKS[withdrawal.network]},
    )


@csrf_exempt
@require_POST
def fireblocks_webhook(request):
    if not ready_networks():
        return HttpResponse(status=404)
    try:
        verify_webhook(request.body, request.headers.get("Fireblocks-Webhook-Signature", ""))
    except WebhookRejected:
        return HttpResponse(status=401)
    except FireblocksError:
        return HttpResponse(status=503)
    try:
        event = json.loads(request.body)
    except ValueError:
        return HttpResponse(status=400)
    # Signing keys are shared across Fireblocks customers, so the workspace must match too.
    if not isinstance(event, dict) or event.get("workspaceId") != settings.FIREBLOCKS_WORKSPACE_ID:
        return HttpResponse(status=403)
    data = event.get("data")
    if (
        event.get("eventType") in ("transaction.created", "transaction.status.updated")
        and isinstance(data, dict)
        and data.get("status") in FINAL_STATUSES
        and data.get("id")
    ):
        try:
            sync_transaction(str(data["id"]))
        except FireblocksError:
            logger.warning("Could not read Fireblocks transaction %s", data["id"])
            return HttpResponse(status=503)
    return HttpResponse(status=200)


@login_required
def asset_intelligence(request):
    wallets = ensure_wallets(request.user) + legacy_wallets(request.user)
    portfolio, insights = build_portfolio(wallets)
    activity_calendar = build_activity_calendar(user=request.user, month_value=request.GET.get("month"))
    form = AffordabilityForm(request.POST or None)
    affordability = None
    if request.method == "POST" and form.is_valid():
        affordability = analyze_affordability(
            user=request.user,
            amount_minor=form.amount_minor,
            currency=form.cleaned_data["currency"],
            safety_buffer_percent=form.cleaned_data["safety_buffer"] if form.cleaned_data["safety_buffer"] is not None else 20,
        )
    return render(
        request,
        "wallet/intelligence.html",
        {"portfolio": portfolio, "insights": insights, "activity_calendar": activity_calendar, "form": form, "affordability": affordability},
    )


@login_required
def transfer_new(request):
    available_minor = _available_minor(request.user)
    form = TransferForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if form.recipient == request.user:
            form.add_error("recipient_key", "Choose another registered user.")
        elif not request.user.is_verified:
            form.add_error(None, "Verify your email before transferring funds.")
        elif form.amount_minor > available_minor:
            form.add_error("amount", "This is more than your available USDT.")
        else:
            request.session["transfer_draft"] = {
                "recipient_id": form.recipient.pk,
                "recipient_name": form.recipient.public_name,
                "recipient_key": form.recipient.transfer_key,
                "amount_minor": form.amount_minor,
                "amount": str(form.cleaned_data["amount"]),
                "currency": form.cleaned_data["currency"],
                "idempotency_key": str(uuid.uuid4()),
                "created_at": timezone.now().isoformat(),
            }
            return redirect("wallet:transfer_confirm")
    limits = [_display_limit(status) for status in transfer_limit_status(request.user).values()]
    return render(
        request,
        "wallet/transfer_form.html",
        {"form": form, "transfer_limits": limits, "available": _format_amount(available_minor, WALLET_ASSET)},
    )


@login_required
def transfer_confirm(request):
    draft = request.session.get("transfer_draft")
    if not draft:
        messages.error(request, "Transfer review expired. Start again.")
        return redirect("wallet:transfer_new")
    if draft.get("currency") != WALLET_ASSET:
        request.session.pop("transfer_draft", None)
        messages.error(request, "Only USDT transfers are available. Start again.")
        return redirect("wallet:transfer_new")
    try:
        created_at = datetime.fromisoformat(draft["created_at"])
    except (KeyError, TypeError, ValueError):
        created_at = None
    if not created_at or created_at < timezone.now() - timedelta(minutes=10):
        request.session.pop("transfer_draft", None)
        messages.error(request, "Transfer review expired after 10 minutes. Start again.")
        return redirect("wallet:transfer_new")
    form = TransferConfirmationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if not request.user.check_password(form.cleaned_data["password"]):
            form.add_error("password", "Password is incorrect.")
        else:
            try:
                recipient = request.user.__class__.objects.get(pk=draft["recipient_id"], is_active=True, is_verified=True)
                post_transfer(
                    sender=request.user,
                    recipient=recipient,
                    amount_minor=draft["amount_minor"],
                    currency=draft["currency"],
                    idempotency_key=draft["idempotency_key"],
                    step_up_verified=True,
                )
            except request.user.__class__.DoesNotExist:
                form.add_error(None, "This recipient cannot receive transfers right now.")
            except (ValidationError, PermissionDenied) as exc:
                form.add_error(None, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc))
            else:
                request.session.pop("transfer_draft", None)
                messages.success(request, "Transfer posted.")
                return redirect("dashboard")
    status = transfer_limit_status(request.user)[draft["currency"]]
    return render(
        request,
        "wallet/transfer_confirm.html",
        {"form": form, "draft": draft, "transfer_limit": _display_limit(status)},
    )


@login_required
def transfer_detail(request, transfer_id):
    transfer = Transfer.objects.filter(pk=transfer_id).filter(sender=request.user).select_related("recipient").first()
    if not transfer:
        transfer = Transfer.objects.filter(pk=transfer_id, recipient=request.user).select_related("sender").first()
    if not transfer:
        raise PermissionDenied("This transfer does not belong to you.")
    return render(request, "wallet/transfer_detail.html", {"transfer": transfer})
