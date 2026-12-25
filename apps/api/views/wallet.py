from django.contrib.auth import get_user_model
from django.db.models import Q
from django.http import Http404

from apps.wallet.fireblocks import ready_networks
from apps.wallet.forms import TransferForm
from apps.wallet.models import LedgerEntry, Transfer
from apps.wallet.services import WALLET_ASSET, ensure_wallets, legacy_wallets, post_transfer, transfer_limit_status

from ..drafts import load_draft, make_draft, require_password
from ..http import ApiError, api_view, form_data, iso, json_response, money, paginate, parse_json, raise_form_errors
from ..serializers import party, serialize_ledger_entry, serialize_transfer


def _limit(status):
    currency = status["currency"]
    return {
        "currency": currency,
        "daily_limit": None if status["daily_limit_minor"] is None else money(status["daily_limit_minor"], currency),
        "sent_today": money(status["sent_minor"], currency),
        "remaining": None if status["remaining_minor"] is None else money(status["remaining_minor"], currency),
    }


def _usd_equivalent(wallet):
    """Older BDT/CNY balances are read-only history; show what they are worth in USD today."""
    from apps.fx.services import get_rate, local_minor_to_usd_minor

    if wallet.currency in ("USD", WALLET_ASSET):
        return money(wallet.balance_minor, "USD")
    rate = get_rate(wallet.currency)
    return None if rate is None else money(local_minor_to_usd_minor(wallet.balance_minor, rate), "USD")


@api_view(["GET"])
def overview(request):
    wallet = ensure_wallets(request.user)[0]
    return json_response({
        "wallet": {
            "currency": WALLET_ASSET,
            "balance": money(wallet.balance_minor, WALLET_ASSET),
            "reserved": money(wallet.reserved_minor, WALLET_ASSET),
            "available": money(wallet.balance_minor - wallet.reserved_minor, WALLET_ASSET),
            "is_active": wallet.is_active,
        },
        # Older currency balances are read-only history.
        "legacy_wallets": [
            {"currency": item.currency, "balance": money(item.balance_minor, item.currency), "usd_equivalent": _usd_equivalent(item)}
            for item in legacy_wallets(request.user)
        ],
        "transfer_limit": _limit(transfer_limit_status(request.user)[WALLET_ASSET]),
        "custody_networks": ready_networks(),
    })


@api_view(["GET"])
def ledger(request):
    entries = (
        LedgerEntry.objects.filter(account__owner=request.user)
        .select_related("transaction", "account")
        .order_by("-created_at", "-pk")
    )
    return json_response(paginate(request, entries, serialize_ledger_entry))


def _user_transfers(user):
    return Transfer.objects.filter(Q(sender=user) | Q(recipient=user)).select_related(
        "sender__profile", "recipient__profile",
    )


@api_view(["GET"])
def transfers(request):
    items = _user_transfers(request.user).order_by("-created_at")
    return json_response(paginate(request, items, lambda item: serialize_transfer(item, request.user)))


@api_view(["GET"])
def transfer_detail(request, transfer_id):
    transfer = _user_transfers(request.user).filter(pk=transfer_id).first()
    if transfer is None:
        raise Http404
    return json_response({"transfer": serialize_transfer(transfer, request.user)})


@api_view(["POST"])
def transfer_preview(request):
    """Validate a transfer and return a signed 10-minute review draft. No money moves."""
    wallet = ensure_wallets(request.user)[0]
    available_minor = wallet.balance_minor - wallet.reserved_minor
    form = TransferForm(form_data(parse_json(request), ("recipient_key", "amount", "currency")))
    if not form.is_valid():
        raise_form_errors(form)
    if form.recipient == request.user:
        raise ApiError(400, "validation_error", "Check the highlighted fields.", {"recipient_key": ["Choose another registered user."]})
    if not request.user.is_verified:
        raise ApiError(403, "email_unverified", "Verify your email before transferring funds.")
    if form.amount_minor > available_minor:
        raise ApiError(400, "validation_error", "Check the highlighted fields.", {"amount": ["This is more than your available USDT."]})
    token, expires_at = make_draft("transfer", request.user, {
        "recipient_id": form.recipient.pk,
        "amount_minor": form.amount_minor,
        "currency": form.cleaned_data["currency"],
    })
    return json_response({
        "draft_token": token,
        "expires_at": iso(expires_at),
        "recipient": party(form.recipient),
        "amount": money(form.amount_minor, form.cleaned_data["currency"]),
        "available": money(available_minor, WALLET_ASSET),
        "transfer_limit": _limit(transfer_limit_status(request.user)[WALLET_ASSET]),
        "requires_password": True,
    })


@api_view(["POST"])
def transfer_confirm(request):
    """Post a reviewed transfer after password re-entry, like the web confirmation step."""
    data = parse_json(request)
    draft = load_draft("transfer", request.user, data.get("draft_token"))
    require_password(request.user, data.get("password"))
    if draft.get("currency") != WALLET_ASSET:
        raise ApiError(400, "validation_error", "Only USDT transfers are available. Start again.")
    recipient = get_user_model().objects.filter(pk=draft["recipient_id"], is_active=True, is_verified=True).first()
    if recipient is None:
        raise ApiError(400, "recipient_unavailable", "This recipient cannot receive transfers right now.")
    transfer = post_transfer(
        sender=request.user,
        recipient=recipient,
        amount_minor=draft["amount_minor"],
        currency=draft["currency"],
        idempotency_key=f"api:{draft['key']}",
        step_up_verified=True,
    )
    transfer = _user_transfers(request.user).get(pk=transfer.pk)
    return json_response({"transfer": serialize_transfer(transfer, request.user)}, status=201)
