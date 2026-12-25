"""Built-in sandbox OAuth provider and store API.

It behaves like a third-party platform: an authorization-code grant with PKCE (S256), one-time
codes, expiring bearer tokens with refresh rotation, revocation, and per-account carts and
orders. Only SHA-256 hashes of codes and tokens are stored. Orders are simulated: nothing is
charged and no Finova or Web3 funds move.
"""

import base64
import hashlib
import re
import secrets
from datetime import timedelta
from urllib.parse import urlencode

from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from ..models import SandboxAccount, SandboxCartLine, SandboxGrant, SandboxOrder
from ..sandbox_catalog import find_listing, listings_for
from .base import Offer, ProviderAuthError, ProviderError, TokenSet

CODE_TTL = timedelta(minutes=2)
ACCESS_TTL = timedelta(hours=1)
MAX_CART_QUANTITY = 20


def _hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


def pkce_challenge(verifier):
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _tokens(text):
    words = re.findall(r"[a-z0-9']+", text.lower())
    return {word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word for word in words}


# Authorization server


def issue_code(*, user, spec, redirect_uri, code_challenge, scopes):
    account, _ = SandboxAccount.objects.get_or_create(owner=user, provider=spec.slug)
    code = secrets.token_urlsafe(32)
    SandboxGrant.objects.create(
        account=account, scopes=[scope for scope in scopes if scope in spec.capabilities], redirect_uri=redirect_uri,
        code_hash=_hash(code), code_challenge=code_challenge, code_expires_at=timezone.now() + CODE_TTL,
    )
    return code


@transaction.atomic
def _exchange(*, spec, code, code_verifier, redirect_uri):
    grant = (
        SandboxGrant.objects.select_for_update().select_related("account")
        .filter(code_hash=_hash(code or ""), account__provider=spec.slug).first()
    )
    if grant is None or grant.revoked_at or grant.code_expires_at <= timezone.now():
        raise ProviderAuthError("The authorization code is invalid or expired. Try connecting again.")
    grant.code_hash = None  # one-time use, even when the checks below fail
    if grant.redirect_uri != redirect_uri or not code_verifier or pkce_challenge(code_verifier) != grant.code_challenge:
        grant.revoked_at = timezone.now()
        grant.save(update_fields=("code_hash", "revoked_at"))
        raise ProviderAuthError("The authorization could not be verified. Try connecting again.")
    access, refresh = f"sbx_at_{secrets.token_urlsafe(32)}", f"sbx_rt_{secrets.token_urlsafe(32)}"
    grant.access_token_hash, grant.refresh_token_hash = _hash(access), _hash(refresh)
    grant.access_expires_at = timezone.now() + ACCESS_TTL
    grant.save(update_fields=("code_hash", "access_token_hash", "refresh_token_hash", "access_expires_at"))
    label = f"Sandbox account #{grant.account_id}"
    return TokenSet(access, refresh, int(ACCESS_TTL.total_seconds()), tuple(grant.scopes), label)


@transaction.atomic
def _refresh(*, spec, refresh_token):
    grant = (
        SandboxGrant.objects.select_for_update()
        .filter(refresh_token_hash=_hash(refresh_token or ""), account__provider=spec.slug, revoked_at__isnull=True).first()
    )
    if grant is None:
        raise ProviderAuthError("The connection was revoked. Reconnect to continue.")
    access, refresh = f"sbx_at_{secrets.token_urlsafe(32)}", f"sbx_rt_{secrets.token_urlsafe(32)}"
    grant.access_token_hash, grant.refresh_token_hash = _hash(access), _hash(refresh)
    grant.access_expires_at = timezone.now() + ACCESS_TTL
    grant.save(update_fields=("access_token_hash", "refresh_token_hash", "access_expires_at"))
    return TokenSet(access, refresh, int(ACCESS_TTL.total_seconds()), tuple(grant.scopes))


def _revoke(*, spec, token):
    digest = _hash(token or "")
    SandboxGrant.objects.filter(account__provider=spec.slug, revoked_at__isnull=True).filter(
        Q(access_token_hash=digest) | Q(refresh_token_hash=digest)
    ).update(revoked_at=timezone.now(), access_token_hash=None, refresh_token_hash=None)


def authenticate(spec, access_token, scope):
    grant = (
        SandboxGrant.objects.select_related("account")
        .filter(access_token_hash=_hash(access_token or ""), account__provider=spec.slug, revoked_at__isnull=True).first()
    )
    if grant is None or not grant.access_expires_at or grant.access_expires_at <= timezone.now():
        raise ProviderAuthError("The store rejected the saved sign-in. Reconnect to continue.")
    if scope not in grant.scopes:
        raise ProviderError("This connection was not granted that permission at the store.")
    return grant.account


class SandboxAdapter:
    def __init__(self, spec):
        self.spec = spec

    # OAuth

    def authorization_url(self, *, state, code_challenge, redirect_uri):
        query = urlencode({
            "client_id": self.spec.slug, "redirect_uri": redirect_uri, "response_type": "code",
            "scope": " ".join(self.spec.capabilities), "state": state,
            "code_challenge": code_challenge, "code_challenge_method": "S256",
        })
        return f"{reverse('connectors:sandbox_authorize')}?{query}"

    def exchange_code(self, *, code, code_verifier, redirect_uri):
        return _exchange(spec=self.spec, code=code, code_verifier=code_verifier, redirect_uri=redirect_uri)

    def refresh(self, refresh_token):
        return _refresh(spec=self.spec, refresh_token=refresh_token)

    def revoke(self, token):
        _revoke(spec=self.spec, token=token)

    # Store API

    def search(self, access_token, *, query, category, connection_id=""):
        capability = {"travel": "travel.search", "hotel": "hotel.search", "food": "food.search"}.get(category, "catalog.search")
        authenticate(self.spec, access_token, capability)
        wanted = _tokens(query)
        scored = []
        for item in listings_for(self.spec.slug):
            if category in ("electronics", "travel", "hotel", "food") and item["category"] != category:
                continue
            haystack = _tokens(" ".join([item["title"], item["brand"], item["category"], *map(str, item["details"].values())]))
            score = len(wanted & haystack) if wanted else 1
            if score:
                scored.append((score, item))
        best = max((score for score, _ in scored), default=0)
        return [
            Offer(
                source=self.spec.slug, source_name=self.spec.name, sku=item["sku"], title=item["title"],
                price_usd_minor=item["price_usd_minor"], category=item["category"], brand=item["brand"],
                rating=item["rating"], delivery_days=item["delivery_days"], details=item["details"],
                connection_id=connection_id,
            )
            for score, item in scored if score == best
        ]

    def quote(self, access_token, sku, *, scope=None):
        """Current price and availability for one listing, read again just before an approved action."""
        authenticate(self.spec, access_token, scope or self.spec.capabilities[0])
        item = find_listing(self.spec.slug, sku)
        if item is None:
            raise ProviderError("That listing is no longer available.")
        return item

    @transaction.atomic
    def add_to_cart(self, access_token, *, sku, quantity):
        account = authenticate(self.spec, access_token, "cart.write")
        item = find_listing(self.spec.slug, sku)
        if item is None:
            raise ProviderError("That listing is no longer available.")
        if type(quantity) is not int or not 0 < quantity <= MAX_CART_QUANTITY:
            raise ProviderError("Choose a quantity between 1 and 20.")
        line, created = SandboxCartLine.objects.select_for_update().get_or_create(
            account=account, sku=sku,
            defaults={"title": item["title"], "quantity": quantity, "unit_price_usd_minor": item["price_usd_minor"]},
        )
        if not created:
            line.quantity = min(MAX_CART_QUANTITY, line.quantity + quantity)
            line.unit_price_usd_minor = item["price_usd_minor"]
            line.save(update_fields=("quantity", "unit_price_usd_minor"))
        return {"sku": sku, "title": line.title, "quantity": line.quantity, "unit_price_usd_minor": line.unit_price_usd_minor}

    def get_cart(self, access_token, *, scope=None):
        account = authenticate(self.spec, access_token, scope or self.spec.capabilities[0])
        return [
            {"sku": line.sku, "title": line.title, "quantity": line.quantity, "unit_price_usd_minor": line.unit_price_usd_minor,
             "total_usd_minor": line.quantity * line.unit_price_usd_minor}
            for line in account.cart_lines.all()
        ]

    @transaction.atomic
    def remove_from_cart(self, access_token, *, sku):
        account = authenticate(self.spec, access_token, "cart.write")
        account.cart_lines.filter(sku=sku).delete()

    @transaction.atomic
    def place_order(self, access_token):
        account = authenticate(self.spec, access_token, "order.place")
        lines = list(account.cart_lines.select_for_update())
        if not lines:
            raise ProviderError("The cart is empty.")
        snapshot = [
            {"sku": line.sku, "title": line.title, "quantity": line.quantity, "unit_price_usd_minor": line.unit_price_usd_minor}
            for line in lines
        ]
        order = SandboxOrder.objects.create(
            account=account, kind="ORDER", lines=snapshot,
            total_usd_minor=sum(line.quantity * line.unit_price_usd_minor for line in lines),
            confirmation=f"SBX-{secrets.token_hex(5).upper()}",
        )
        account.cart_lines.all().delete()
        return {"confirmation": order.confirmation, "total_usd_minor": order.total_usd_minor, "simulated": True, "charged": False}

    @transaction.atomic
    def hold_booking(self, access_token, *, sku):
        account = authenticate(self.spec, access_token, "booking.hold")
        item = find_listing(self.spec.slug, sku)
        if item is None:
            raise ProviderError("That listing is no longer available.")
        order = SandboxOrder.objects.create(
            account=account, kind="HOLD", lines=[{"sku": sku, "title": item["title"], "quantity": 1, "unit_price_usd_minor": item["price_usd_minor"]}],
            total_usd_minor=item["price_usd_minor"], confirmation=f"SBX-{secrets.token_hex(5).upper()}",
        )
        return {"confirmation": order.confirmation, "total_usd_minor": order.total_usd_minor, "simulated": True, "charged": False}
