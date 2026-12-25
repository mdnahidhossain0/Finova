"""Allowlisted JSON-RPC relay to the configured node provider.

The relay forwards public blockchain reads and already-signed transactions. It
never receives, derives or stores private keys or recovery phrases: every
signing and account-management method is rejected before leaving the server.
"""

import json
import logging

from django.conf import settings
from django.core.exceptions import ValidationError

from security.outbound import post_json_with_status

logger = logging.getLogger(__name__)

MAX_BATCH_SIZE = 20
MAX_REQUEST_BYTES = 300_000
MAX_RESPONSE_BYTES = 3_000_000
BROADCAST_METHODS = frozenset({"eth_sendRawTransaction"})
ALLOWED_METHODS = frozenset({
    "eth_chainId",
    "eth_blockNumber",
    "eth_getBalance",
    "eth_getTransactionCount",
    "eth_getCode",
    "eth_call",
    "eth_estimateGas",
    "eth_gasPrice",
    "eth_maxPriorityFeePerGas",
    "eth_feeHistory",
    "eth_getBlockByNumber",
    "eth_getTransactionByHash",
    "eth_getTransactionReceipt",
    "eth_sendRawTransaction",
    "alchemy_getTokenBalances",
    "alchemy_getTokenMetadata",
    "alchemy_getAssetTransfers",
})


class RelayError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _clean_call(call):
    if not isinstance(call, dict) or call.get("jsonrpc") != "2.0":
        raise RelayError(400, "invalid_request", "Request must be JSON-RPC 2.0.")
    method = call.get("method")
    if not isinstance(method, str) or method not in ALLOWED_METHODS:
        raise RelayError(400, "method_not_allowed", "This JSON-RPC method is not available.")
    params = call.get("params", [])
    if not isinstance(params, list) or len(params) > 8:
        raise RelayError(400, "invalid_request", "JSON-RPC params must be a short array.")
    call_id = call.get("id")
    if isinstance(call_id, bool) or not isinstance(call_id, (int, str)) or len(str(call_id)) > 64:
        raise RelayError(400, "invalid_request", "JSON-RPC id must be a number or short string.")
    return {"jsonrpc": "2.0", "id": call_id, "method": method, "params": params}


def parse_request(body):
    """Return (payload, methods) where payload is safe to forward upstream."""
    if len(body) > MAX_REQUEST_BYTES:
        raise RelayError(413, "request_too_large", "Request is too large.")
    try:
        data = json.loads(body)
    except (ValueError, UnicodeDecodeError) as exc:
        raise RelayError(400, "invalid_json", "Request body must be valid JSON.") from exc
    if isinstance(data, list):
        if not data or len(data) > MAX_BATCH_SIZE:
            raise RelayError(400, "invalid_batch", f"Batches must contain 1 to {MAX_BATCH_SIZE} calls.")
        payload = [_clean_call(call) for call in data]
        return payload, {call["method"] for call in payload}
    payload = _clean_call(data)
    return payload, {payload["method"]}


def _is_rpc_shaped(data):
    items = data if isinstance(data, list) else [data]
    return bool(items) and all(isinstance(item, dict) and ("result" in item or "error" in item) for item in items)


def forward(chain, payload):
    """Send a cleaned payload to the provider. Returns the provider's JSON-RPC body."""
    api_key = settings.ALCHEMY_API_KEY
    if not api_key:
        raise RelayError(503, "provider_not_configured", "The blockchain data provider is not configured.")
    try:
        status, data = post_json_with_status(
            f"https://{chain.alchemy_host}/v2/{api_key}",
            payload=payload,
            headers={},
            allowed_hosts={chain.alchemy_host},
            timeout=settings.WEB3_RPC_TIMEOUT_SECONDS,
            max_bytes=MAX_RESPONSE_BYTES,
        )
    except (ValidationError, ValueError, OSError) as exc:
        # Never log the exception text: the provider URL embeds the API key.
        logger.warning("web3 relay upstream failure chain=%s kind=%s", chain.chain_id, type(exc).__name__)
        raise RelayError(502, "provider_unavailable", "The blockchain data provider is temporarily unavailable.") from None
    if status == 429:
        raise RelayError(429, "provider_rate_limited", "The blockchain data provider is rate limiting requests. Try again shortly.")
    if status in (401, 403):
        logger.error("web3 relay provider rejected credentials chain=%s", chain.chain_id)
        raise RelayError(503, "provider_not_configured", "The blockchain data provider rejected the configured credentials.")
    if status not in (200, 400) or not _is_rpc_shaped(data):
        logger.warning("web3 relay unexpected upstream status chain=%s status=%s", chain.chain_id, status)
        raise RelayError(502, "provider_unavailable", "The blockchain data provider is temporarily unavailable.")
    return data
