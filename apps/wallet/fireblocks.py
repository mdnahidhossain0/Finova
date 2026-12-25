"""Minimal Fireblocks REST client and webhook signature verification."""

import base64
import hashlib
import json
import time
import uuid
from urllib.parse import quote, urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError

from security.outbound import request_json_with_status


SANDBOX_API_HOST = "sandbox-api.fireblocks.io"
REQUEST_TIMEOUT_SECONDS = 15
MAX_RESPONSE_BYTES = 2_000_000
JWKS_CACHE_SECONDS = 3600
JWKS_REFRESH_GAP_SECONDS = 300


class FireblocksError(Exception):
    pass


class FireblocksRejected(FireblocksError):
    """Fireblocks definitely refused the request."""


class FireblocksUnavailable(FireblocksError):
    """The outcome is unknown or temporary, so the same request may be retried."""


class WebhookRejected(Exception):
    pass


def _host(url):
    return (urlsplit(url).hostname or "").lower()


def _is_fireblocks_https(url):
    parts = urlsplit(url)
    host = _host(url)
    return parts.scheme == "https" and (host == "fireblocks.io" or host.endswith(".fireblocks.io"))


def _base_configured():
    base_url = settings.FIREBLOCKS_BASE_URL
    return bool(
        settings.FIREBLOCKS_ENABLED
        and settings.FIREBLOCKS_API_KEY
        and settings.FIREBLOCKS_SECRET_KEY
        and settings.FIREBLOCKS_TREASURY_VAULT_ID
        and settings.FIREBLOCKS_WORKSPACE_ID
        and _is_fireblocks_https(base_url)
        and _is_fireblocks_https(settings.FIREBLOCKS_JWKS_URL)
        and (_host(base_url) == SANDBOX_API_HOST or settings.FIREBLOCKS_ALLOW_NON_SANDBOX)
    )


def asset_id(network):
    return settings.FIREBLOCKS_ASSET_IDS.get(network, "")


def network_for_asset(value):
    return next((code for code, asset in settings.FIREBLOCKS_ASSET_IDS.items() if asset and asset == value), None)


def is_configured(network):
    return _base_configured() and bool(asset_id(network))


def ready_networks():
    return [code for code in settings.FIREBLOCKS_ASSET_IDS if is_configured(code)]


def _b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64url_decode(value):
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _get_json(url):
    try:
        status, payload = request_json_with_status(
            "GET", url, headers={}, allowed_hosts={_host(url)},
            timeout=REQUEST_TIMEOUT_SECONDS, max_bytes=MAX_RESPONSE_BYTES,
        )
    except (OSError, ValueError, ValidationError) as exc:
        raise FireblocksUnavailable("Fireblocks could not be reached.") from exc
    if status != 200 or not isinstance(payload, dict):
        raise FireblocksUnavailable("Fireblocks signing keys are unavailable.")
    return payload


class FireblocksClient:
    def __init__(self):
        if not _base_configured():
            raise FireblocksUnavailable("Fireblocks is not configured.")
        self.base_url = settings.FIREBLOCKS_BASE_URL.rstrip("/")
        self.base_path = urlsplit(self.base_url).path.rstrip("/")
        self.api_key = settings.FIREBLOCKS_API_KEY
        self.private_key = serialization.load_pem_private_key(settings.FIREBLOCKS_SECRET_KEY.encode(), password=None)

    def _token(self, uri, body):
        now = int(time.time())
        header = {"alg": "RS256", "typ": "JWT"}
        claims = {
            "uri": uri,
            "nonce": uuid.uuid4().hex,
            "iat": now,
            "exp": now + 25,
            "sub": self.api_key,
            "bodyHash": hashlib.sha256(body).hexdigest(),
        }
        signing_input = ".".join(
            _b64url(json.dumps(part, separators=(",", ":")).encode()) for part in (header, claims)
        )
        signature = self.private_key.sign(signing_input.encode(), padding.PKCS1v15(), hashes.SHA256())
        return f"{signing_input}.{_b64url(signature)}"

    def _request(self, method, path, payload=None, idempotency_key=None):
        body = b"" if payload is None else json.dumps(payload, separators=(",", ":")).encode()
        uri = f"{self.base_path}{path}"
        headers = {"X-API-Key": self.api_key, "Authorization": f"Bearer {self._token(uri, body)}"}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        try:
            status, result = request_json_with_status(
                method, f"{self.base_url}{path}", body=body if payload is not None else None, headers=headers,
                allowed_hosts={_host(self.base_url)}, timeout=REQUEST_TIMEOUT_SECONDS, max_bytes=MAX_RESPONSE_BYTES,
            )
        except (OSError, ValueError, ValidationError) as exc:
            raise FireblocksUnavailable("Fireblocks could not be reached.") from exc
        if 200 <= status < 300 and isinstance(result, dict):
            return result
        # Credentials, throttling and server errors say nothing about the request itself.
        if 400 <= status < 500 and status not in (401, 403, 408, 429):
            raise FireblocksRejected(f"Fireblocks refused the request with status {status}.")
        raise FireblocksUnavailable(f"Fireblocks returned status {status}.")

    def create_vault(self, owner_id):
        return self._request(
            "POST", "/vault/accounts",
            {"name": f"agentwallet-user-{owner_id}", "hiddenOnUI": True, "autoFuel": True},
            idempotency_key=f"agentwallet-vault-{owner_id}",
        )

    def activate_asset(self, vault_id, asset):
        return self._request(
            "POST", f"/vault/accounts/{quote(vault_id, safe='')}/{quote(asset, safe='')}", {},
            idempotency_key=f"agentwallet-asset-{vault_id}-{asset}",
        )

    def vault_addresses(self, vault_id, asset):
        path = f"/vault/accounts/{quote(vault_id, safe='')}/{quote(asset, safe='')}/addresses_paginated"
        return self._request("GET", path).get("addresses") or []

    def vault_asset(self, vault_id, asset):
        return self._request("GET", f"/vault/accounts/{quote(vault_id, safe='')}/{quote(asset, safe='')}")

    def create_withdrawal(self, *, external_id, network, destination, amount):
        payload = {
            "assetId": asset_id(network),
            "amount": amount,
            "source": {"type": "VAULT_ACCOUNT", "id": settings.FIREBLOCKS_TREASURY_VAULT_ID},
            "destination": {"type": "ONE_TIME_ADDRESS", "oneTimeAddress": {"address": destination}},
            "externalTxId": external_id,
            "note": "Finova USDT withdrawal",
        }
        if network == "POLYGON":
            payload["feeLevel"] = "MEDIUM"
        return self._request("POST", "/transactions", payload, idempotency_key=external_id)

    def transaction(self, transaction_id):
        return self._request("GET", f"/transactions/{quote(transaction_id, safe='')}")

    def transaction_by_external_id(self, external_id):
        return self._request("GET", f"/transactions/external_tx_id/{quote(external_id, safe='')}")


def get_client():
    return FireblocksClient()


def _jwks_keys(*, refresh=False):
    cache_key = "fireblocks:jwks"
    keys = None if refresh else cache.get(cache_key)
    if keys is None:
        payload = _get_json(settings.FIREBLOCKS_JWKS_URL)
        keys = {item["kid"]: item for item in payload.get("keys", []) if isinstance(item, dict) and item.get("kid")}
        cache.set(cache_key, keys, JWKS_CACHE_SECONDS)
    return keys


def _public_key(kid):
    key = _jwks_keys().get(kid)
    if key is None and cache.add("fireblocks:jwks-refresh", 1, JWKS_REFRESH_GAP_SECONDS):
        key = _jwks_keys(refresh=True).get(kid)
    if key is None or key.get("kty") != "RSA":
        raise WebhookRejected("Unknown webhook signing key.")
    try:
        numbers = rsa.RSAPublicNumbers(
            int.from_bytes(_b64url_decode(key["e"]), "big"),
            int.from_bytes(_b64url_decode(key["n"]), "big"),
        )
        return numbers.public_key()
    except (KeyError, TypeError, ValueError) as exc:
        raise WebhookRejected("Invalid webhook signing key.") from exc


def verify_webhook(raw_body, signature_header):
    """Verify the detached RS512 JWS Fireblocks sends with each webhook."""
    parts = (signature_header or "").split(".")
    if len(parts) != 3 or not parts[0] or parts[1] or not parts[2]:
        raise WebhookRejected("Malformed webhook signature.")
    try:
        header = json.loads(_b64url_decode(parts[0]))
        signature = _b64url_decode(parts[2])
    except (ValueError, TypeError) as exc:
        raise WebhookRejected("Malformed webhook signature.") from exc
    if not isinstance(header, dict) or header.get("alg") != "RS512" or not isinstance(header.get("kid"), str):
        raise WebhookRejected("Unsupported webhook signature.")
    signing_input = f"{parts[0]}.{_b64url(raw_body)}".encode()
    try:
        _public_key(header["kid"]).verify(signature, signing_input, padding.PKCS1v15(), hashes.SHA512())
    except InvalidSignature as exc:
        raise WebhookRejected("Webhook signature does not match.") from exc
