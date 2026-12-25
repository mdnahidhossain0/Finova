from dataclasses import dataclass, field


class ProviderError(Exception):
    """The provider could not complete a request. The message is safe to show to the user."""


class ProviderAuthError(ProviderError):
    """The stored token was rejected; the user must reconnect."""


@dataclass(frozen=True)
class Capability:
    code: str
    label: str
    # Sensitive capabilities change something at the provider (cart, order, booking, calendar).
    # Each use needs the user's explicit approval, even when the capability is granted.
    sensitive: bool = False


CAPABILITIES = {
    capability.code: capability
    for capability in (
        Capability("catalog.search", "Search products and prices"),
        Capability("cart.write", "Add items to your cart", sensitive=True),
        Capability("order.place", "Place orders", sensitive=True),
        Capability("travel.search", "Search flights"),
        Capability("hotel.search", "Search hotels"),
        Capability("food.search", "Search restaurants and menus"),
        Capability("booking.hold", "Hold bookings", sensitive=True),
        Capability("email.read", "Read email messages (read-only)"),
        Capability("calendar.read", "See calendar events"),
        Capability("calendar.write", "Create calendar events", sensitive=True),
    )
}

SEARCH_CAPABILITY = {
    "electronics": "catalog.search",
    "general": "catalog.search",
    "travel": "travel.search",
    "hotel": "hotel.search",
    "food": "food.search",
}


@dataclass(frozen=True)
class ProviderSpec:
    slug: str
    name: str
    category: str  # ecommerce, travel, hotel, food, productivity
    description: str
    capabilities: tuple
    kind: str  # "sandbox" or "google"
    sandbox: bool = False
    search_categories: tuple = ()

    @property
    def category_label(self):
        return {"ecommerce": "Shopping", "travel": "Travel", "hotel": "Hotels", "food": "Food delivery",
                "productivity": "Email and calendar"}.get(self.category, self.category.title())

    @property
    def capability_objects(self):
        return [CAPABILITIES[code] for code in self.capabilities]


@dataclass(frozen=True)
class TokenSet:
    access_token: str
    refresh_token: str = ""
    expires_in: int | None = None
    scopes: tuple = ()
    account_label: str = ""


@dataclass(frozen=True)
class Offer:
    """One normalized search result from any source."""

    source: str  # provider slug, or "finova-catalog"
    source_name: str
    sku: str
    title: str
    price_usd_minor: int
    category: str = "general"
    brand: str = ""
    rating: float | None = None
    delivery_days: int | None = None
    in_stock: bool = True
    details: dict = field(default_factory=dict)
    connection_id: str = ""
    catalog_item_id: int | None = None

    def as_dict(self):
        return {
            "source": self.source, "source_name": self.source_name, "sku": self.sku, "title": self.title,
            "price_usd_minor": self.price_usd_minor, "category": self.category, "brand": self.brand,
            "rating": self.rating, "delivery_days": self.delivery_days, "in_stock": self.in_stock,
            "details": dict(self.details), "connection_id": self.connection_id, "catalog_item_id": self.catalog_item_id,
        }
