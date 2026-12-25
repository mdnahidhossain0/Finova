"""USDT on TON and Polygon through Fireblocks. Every action stays off until custody is configured."""

from django.conf import settings
from django.http import Http404

from apps.wallet.custody import deposit_address_for, request_withdrawal, withdrawal_fee_minor
from apps.wallet.fireblocks import FireblocksError, is_configured, ready_networks
from apps.wallet.forms import ExternalTransferForm
from apps.wallet.intelligence import assess_external_transaction
from apps.wallet.models import ChainDeposit, ChainWithdrawal, DepositAddress
from apps.wallet.networks import FEE_ESTIMATES_CHECKED, WALLET_NETWORKS
from apps.wallet.services import WALLET_ASSET, ensure_wallets

from ..drafts import load_draft, make_draft, require_password
from ..http import ApiError, api_view, form_data, iso, json_response, money, paginate, parse_json, raise_form_errors
from ..serializers import serialize_deposit, serialize_withdrawal


def _network(info, ready, address):
    return {
        "code": info.code,
        "name": info.name,
        "token_standard": info.token_standard,
        "address_format": info.address_format,
        "fee_estimate": info.fee_estimate,
        "token_contract": info.token_contract,
        "warning": info.wrong_network_warning,
        "ready": info.code in ready,
        "deposit_address": {"address": address.address, "tag": address.tag} if address else None,
    }


@api_view(["GET"])
def overview(request):
    ready = ready_networks()
    addresses = {item.network: item for item in DepositAddress.objects.filter(owner=request.user)}
    return json_response({
        "enabled": bool(ready),
        "networks": [_network(info, ready, addresses.get(info.code)) for info in WALLET_NETWORKS.values()],
        "withdrawal_fee": money(withdrawal_fee_minor(), WALLET_ASSET),
        "minimum_withdrawal": money(settings.CUSTODY_MIN_WITHDRAWAL_MINOR, WALLET_ASSET),
        "minimum_deposit": money(settings.CUSTODY_MIN_DEPOSIT_MINOR, WALLET_ASSET),
        "fees_checked": FEE_ESTIMATES_CHECKED,
    })


@api_view(["POST"])
def deposit_address(request):
    network = str(parse_json(request).get("network", ""))
    if network not in WALLET_NETWORKS:
        raise ApiError(400, "validation_error", "USDT can only be received on TON or Polygon.")
    try:
        item = deposit_address_for(request.user, network)
    except FireblocksError as exc:
        raise ApiError(503, "custody_unavailable", "The deposit address could not be created. Try again shortly.") from exc
    return json_response({"network": network, "address": item.address, "tag": item.tag}, status=201)


@api_view(["GET"])
def deposits(request):
    items = ChainDeposit.objects.filter(owner=request.user).order_by("-created_at")
    return json_response(paginate(request, items, serialize_deposit))


@api_view(["GET"])
def withdrawals(request):
    items = ChainWithdrawal.objects.filter(owner=request.user).order_by("-created_at")
    return json_response(paginate(request, items, serialize_withdrawal))


@api_view(["GET"])
def withdrawal_detail(request, withdrawal_id):
    item = ChainWithdrawal.objects.filter(pk=withdrawal_id, owner=request.user).first()
    if item is None:
        raise Http404
    return json_response({"withdrawal": serialize_withdrawal(item)})


@api_view(["POST"])
def withdrawal_preview(request):
    """Check the destination and amount. Funds move only after password confirmation."""
    form = ExternalTransferForm(form_data(parse_json(request), ("network", "currency", "destination", "amount", "confirm_network")))
    if not form.is_valid():
        raise_form_errors(form)
    wallet = ensure_wallets(request.user)[0]
    available_minor = wallet.balance_minor - wallet.reserved_minor
    network = form.cleaned_data["network"]
    custody_ready = is_configured(network)
    fee_minor = withdrawal_fee_minor()
    assessment = assess_external_transaction(
        network=network,
        destination=form.cleaned_data["destination"],
        amount=form.cleaned_data["amount"],
        available_minor=available_minor - fee_minor if custody_ready else available_minor,
    )
    amount_minor = int(form.cleaned_data["amount"] * 100)
    body = {
        "custody_ready": custody_ready,
        "assessment": assessment,
        "amount": money(amount_minor, WALLET_ASSET),
        "fee": money(fee_minor, WALLET_ASSET),
        "total": money(amount_minor + fee_minor, WALLET_ASSET),
        "available": money(available_minor, WALLET_ASSET),
        "draft_token": None,
        "expires_at": None,
        "requires_password": True,
    }
    if custody_ready and amount_minor < settings.CUSTODY_MIN_WITHDRAWAL_MINOR:
        minimum = money(settings.CUSTODY_MIN_WITHDRAWAL_MINOR, WALLET_ASSET)["display"]
        raise ApiError(400, "validation_error", "Check the highlighted fields.", {"amount": [f"The minimum withdrawal is {minimum} USDT."]})
    if custody_ready and assessment["status"] == "PASS":
        token, expires_at = make_draft("withdrawal", request.user, {
            "network": network,
            "destination": form.cleaned_data["destination"],
            "amount_minor": amount_minor,
        })
        body["draft_token"] = token
        body["expires_at"] = iso(expires_at)
    return json_response(body)


@api_view(["POST"])
def withdrawal_confirm(request):
    data = parse_json(request)
    draft = load_draft("withdrawal", request.user, data.get("draft_token"))
    require_password(request.user, data.get("password"))
    withdrawal = request_withdrawal(
        owner=request.user,
        network=draft["network"],
        destination=draft["destination"],
        amount_minor=draft["amount_minor"],
        idempotency_key=f"api:{draft['key']}",
        step_up_verified=True,
    )
    return json_response({"withdrawal": serialize_withdrawal(withdrawal)}, status=201)
