from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import render
from django.urls import reverse
from django.utils.crypto import salted_hmac
from django.views.decorators.http import require_GET, require_POST

from security.rate_limits import consume_limit

from .chains import enabled_chains, get_chain
from .rpc import BROADCAST_METHODS, RelayError, forward, parse_request


def _require_enabled():
    if not settings.WEB3_WALLET_ENABLED:
        raise Http404("Web3 wallet is disabled.")


def _error(status, code, message, retry_after=None):
    response = JsonResponse({"error": {"code": code, "message": message}}, status=status)
    response["Cache-Control"] = "no-store"
    if retry_after:
        response["Retry-After"] = str(retry_after)
    return response


def _can_broadcast(user):
    return not settings.KYC_ENFORCEMENT_ENABLED or user.is_staff or user.has_approved_kyc


@login_required
@require_GET
def wallet_app(request):
    _require_enabled()
    config = {
        "rpcUrl": reverse("web3:rpc", kwargs={"chain_id": 0}).replace("/0/", "/{chainId}/"),
        "csrfToken": get_token(request),
        # Opaque per-user namespace for browser storage; reveals nothing about the account.
        "vaultNamespace": salted_hmac("web3-vault-namespace", str(request.user.pk)).hexdigest()[:32],
        "chains": [chain.public_config() for chain in enabled_chains()],
        "providerConfigured": bool(settings.ALCHEMY_API_KEY),
        "reownProjectId": settings.REOWN_PROJECT_ID,
        "canBroadcast": _can_broadcast(request.user),
        "kycUrl": reverse("accounts:kyc"),
        "appName": "Finova",
    }
    return render(request, "web3/wallet.html", {"web3_config": config})


@require_POST
def rpc_proxy(request, chain_id):
    _require_enabled()
    if not request.user.is_authenticated:
        return _error(401, "authentication_required", "Sign in to use the wallet.")
    chain = get_chain(chain_id)
    if chain is None:
        return _error(404, "unsupported_chain", "This network is not supported.")
    if request.content_type != "application/json":
        return _error(415, "unsupported_media_type", "Send JSON-RPC as application/json.")
    try:
        payload, methods = parse_request(request.body)
        if methods & BROADCAST_METHODS:
            if not _can_broadcast(request.user):
                return _error(403, "kyc_required", "Complete KYC before sending transactions.")
            if settings.RATE_LIMIT_ENABLED:
                allowed, retry_after = consume_limit("web3-broadcast", str(request.user.pk), limit=20, window=300)
                if not allowed:
                    return _error(429, "rate_limited", "Too many transactions submitted. Wait before trying again.", retry_after)
        data = forward(chain, payload)
    except RelayError as exc:
        return _error(exc.status, exc.code, exc.message)
    response = JsonResponse(data, safe=False)
    response["Cache-Control"] = "no-store"
    return response
