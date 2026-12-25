"""Registry of platforms a user can connect, and the adapter that talks to each one.

Sandbox providers are fictional stores served by this app (see sandbox.py). Google turns on
only when GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET are set in the environment.
"""

from django.conf import settings

from .base import CAPABILITIES, Capability, Offer, ProviderAuthError, ProviderError, ProviderSpec, TokenSet

SPECS = (
    ProviderSpec(
        slug="sandbox-volt", name="Volt Electronics", category="ecommerce", kind="sandbox", sandbox=True,
        description="Laptops, phones and accessories. Sandbox store with simulated carts and orders.",
        capabilities=("catalog.search", "cart.write", "order.place"), search_categories=("electronics", "general"),
    ),
    ProviderSpec(
        slug="sandbox-bazaarline", name="Bazaarline Marketplace", category="ecommerce", kind="sandbox", sandbox=True,
        description="Marketplace with electronics and home goods. Sandbox store with simulated carts and orders.",
        capabilities=("catalog.search", "cart.write", "order.place"), search_categories=("electronics", "general"),
    ),
    ProviderSpec(
        slug="sandbox-skyroute", name="SkyRoute Travel", category="travel", kind="sandbox", sandbox=True,
        description="Domestic and regional flights. Sandbox fares; booking holds are simulated.",
        capabilities=("travel.search", "booking.hold"), search_categories=("travel",),
    ),
    ProviderSpec(
        slug="sandbox-staynest", name="StayNest Hotels", category="hotel", kind="sandbox", sandbox=True,
        description="Hotels and serviced apartments. Sandbox rates; booking holds are simulated.",
        capabilities=("hotel.search", "booking.hold"), search_categories=("hotel",),
    ),
    ProviderSpec(
        slug="sandbox-tiffingo", name="TiffinGo Food", category="food", kind="sandbox", sandbox=True,
        description="Restaurant delivery. Sandbox menus; orders are simulated and never delivered.",
        capabilities=("food.search", "cart.write", "order.place"), search_categories=("food",),
    ),
    ProviderSpec(
        slug="google", name="Google (Gmail and Calendar)", category="productivity", kind="google",
        description="Read order and booking emails, see your calendar, and add events you approve.",
        capabilities=("email.read", "calendar.read", "calendar.write"),
    ),
)
_BY_SLUG = {spec.slug: spec for spec in SPECS}


def get_spec(slug):
    return _BY_SLUG.get(slug)


def is_enabled(spec):
    if spec is None:
        return False
    if spec.sandbox:
        return bool(getattr(settings, "CONNECTORS_SANDBOX_ENABLED", False))
    if spec.kind == "google":
        return bool(settings.GOOGLE_OAUTH_CLIENT_ID and settings.GOOGLE_OAUTH_CLIENT_SECRET)
    return False


def available_specs():
    return [spec for spec in SPECS if is_enabled(spec)]


def get_adapter(spec):
    if spec.kind == "sandbox":
        from .sandbox import SandboxAdapter

        return SandboxAdapter(spec)
    if spec.kind == "google":
        from .google import GoogleAdapter

        return GoogleAdapter(spec)
    raise ProviderError("This platform is not supported.")


__all__ = [
    "CAPABILITIES", "Capability", "Offer", "ProviderAuthError", "ProviderError", "ProviderSpec", "SPECS", "TokenSet",
    "available_specs", "get_adapter", "get_spec", "is_enabled",
]
