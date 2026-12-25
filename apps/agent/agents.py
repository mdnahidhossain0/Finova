"""Specialist agents. Each one runs a single step and returns a StepResult.

Search and read-only agents act on their own within the permissions the user granted. Agents
that would change something at a platform only prepare an approval snapshot; `execute_approved`
performs the action after the owner approves that exact snapshot.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime

from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from apps.connectors.models import Connection
from apps.connectors.providers import CAPABILITIES, Offer, ProviderError
from apps.connectors.providers.base import SEARCH_CAPABILITY
from apps.connectors.services import use_connection

from .models import ApprovalRequest, TaskStep

FINOVA_CATALOG = "finova-catalog"
WEIGHTS = {
    "BALANCED": (0.45, 0.35, 0.20),
    "PRICE": (0.70, 0.20, 0.10),
    "RATING": (0.25, 0.60, 0.15),
    "DELIVERY": (0.30, 0.20, 0.50),
}


@dataclass
class StepResult:
    status: str
    message: str
    output: dict = field(default_factory=dict)
    level: str = "INFO"
    approval: dict | None = None  # {"action", "snapshot", "connection"}


def usd(minor):
    return f"{minor // 100:,}.{minor % 100:02d} USD"


def _connection(step):
    if step.connection_id is None:
        if step.agent in ("email", "calendar", "calendar_create"):
            raise ProviderError("Connect Google in Connections and allow email or calendar access first.")
        raise ProviderError("This step lost its platform connection. Reconnect the platform and run the task again.")
    return Connection.objects.get(pk=step.connection_id)


def _prior(context, agent):
    return [s for s in context["steps"] if s.agent == agent]


# Search


def _catalog_offers(query):
    from apps.shopping.models import CatalogItem

    words = {w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 1}
    offers = []
    for item in CatalogItem.objects.filter(in_stock=True).order_by("price_minor")[:200]:
        title_words = set(re.findall(r"[a-z0-9]+", f"{item.title} {item.variant}".lower()))
        title_words |= {w[:-1] for w in title_words if w.endswith("s")}
        if words and words & title_words:
            offers.append(Offer(
                source=FINOVA_CATALOG, source_name=f"Finova catalog · {item.seller}", sku=item.sku, title=item.title,
                price_usd_minor=item.price_minor, details={"variant": item.variant} if item.variant else {},
                catalog_item_id=item.pk,
            ))
    return offers


def run_search(task, step, context):
    intent = context["intent"]
    category = intent["category"]
    if step.input.get("source") == FINOVA_CATALOG:
        offers = _catalog_offers(intent["query"])
        source_name = "Finova catalog"
    else:
        connection = _connection(step)
        capability = SEARCH_CAPABILITY.get(category, "catalog.search")
        with use_connection(connection, capability) as (adapter, token):
            offers = adapter.search(token, query=intent["query"], category=category, connection_id=str(connection.pk))
        source_name = connection.spec.name
    budget = context["budget_usd_minor"]
    within = [offer for offer in offers if budget is None or offer.price_usd_minor <= budget]
    over = len(offers) - len(within)
    message = f"{source_name}: {len(within)} match{'es' if len(within) != 1 else ''} for “{intent['query']}”"
    if over:
        message += f", {over} over budget"
    return StepResult("DONE", message + ".", {"offers": [offer.as_dict() for offer in within], "over_budget": over})


# Compare


def rank_offers(offers, *, preference, brands=()):
    if not offers:
        return []
    priority = preference.priority if preference else "BALANCED"
    w_price, w_rating, w_delivery = WEIGHTS.get(priority, WEIGHTS["BALANCED"])
    avoided = {b.lower() for b in (preference.avoided_brands if preference else [])}
    favorite = {b.lower() for b in (preference.favorite_brands if preference else [])}
    preferred_sources = set(preference.preferred_providers if preference else [])
    wanted = {b.lower() for b in brands}
    pool = [o for o in offers if (o.get("brand") or "").lower() not in avoided]
    if wanted:
        pool = [o for o in pool if (o.get("brand") or "").lower() in wanted] or pool
    if not pool:
        return []
    cheapest = min(o["price_usd_minor"] for o in pool)
    known_days = [o["delivery_days"] for o in pool if o.get("delivery_days") is not None]
    fastest = min(known_days) if known_days else None
    ranked = []
    for offer in pool:
        price_score = cheapest / offer["price_usd_minor"]
        rating = offer.get("rating")
        rating_score = max(0.0, min(1.0, (rating - 3) / 2)) if rating is not None else 0.4
        days = offer.get("delivery_days")
        delivery_score = (fastest + 1) / (days + 1) if days is not None and fastest is not None else 0.5
        score = w_price * price_score + w_rating * rating_score + w_delivery * delivery_score
        reasons = []
        if offer["price_usd_minor"] == cheapest:
            reasons.append("lowest price")
        if rating is not None and rating == max((o.get("rating") or 0) for o in pool):
            reasons.append(f"top rated ({rating})")
        if days is not None and days == fastest:
            reasons.append("fastest delivery" if days else "same-day")
        if (offer.get("brand") or "").lower() in favorite:
            score += 0.08
            reasons.append("a brand you like")
        if offer["source"] in preferred_sources:
            score += 0.04
            reasons.append("a store you prefer")
        ranked.append({**offer, "score": round(score, 4), "reasons": reasons})
    ranked.sort(key=lambda o: (-o["score"], o["price_usd_minor"], o["sku"]))
    # Point out the same model sold cheaper elsewhere.
    by_title = {}
    for offer in ranked:
        by_title.setdefault(offer["title"].lower(), []).append(offer)
    for same in by_title.values():
        if len(same) > 1:
            low = min(same, key=lambda o: o["price_usd_minor"])
            for offer in same:
                if offer is not low:
                    offer["reasons"].append(f"{usd(offer['price_usd_minor'] - low['price_usd_minor'])} more than at {low['source_name']}")
    return ranked[:10]


def _singular(word):
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def _head_noun(title):
    words = re.findall(r"[a-z]+", title.lower())
    return _singular(words[-1]) if words else ""


def relevant(offers, query, category):
    """Prefer listings whose main noun is what was asked for (a laptop, not a laptop stand or bag)."""
    if category not in ("electronics", "general"):
        return offers
    wanted = {_singular(word) for word in re.findall(r"[a-z]+", query.lower())}
    heads = [offer for offer in offers if _head_noun(offer["title"]) in wanted]
    return heads or offers


def run_compare(task, step, context):
    offers = [offer for s in _prior(context, "search") if s.status == TaskStep.Status.DONE for offer in s.output.get("offers", [])]
    offers = relevant(offers, context["intent"].get("query", ""), context["intent"].get("category", ""))
    ranked = rank_offers(offers, preference=context["preference"], brands=context["intent"].get("brands") or [])
    if not ranked:
        hint = " Connect a store in Connections to search more places." if not context["has_connections"] else ""
        return StepResult("DONE", "No options matched the request within budget." + hint, {"ranked": []}, level="WARNING")
    best = ranked[0]
    sources = len({o["source"] for o in ranked})
    message = f"Compared {len(ranked)} option{'s' if len(ranked) != 1 else ''} from {sources} source{'s' if sources != 1 else ''}. Best: {best['title']} at {best['source_name']} for {usd(best['price_usd_minor'])}."
    return StepResult("DONE", message, {"ranked": ranked, "best": best}, level="SUCCESS")


def _ranked(context):
    compare = [s for s in _prior(context, "compare") if s.status == TaskStep.Status.DONE]
    return compare[-1].output.get("ranked", []) if compare else []


def _cap_exceeded(context, amount):
    cap = context["preference"].spend_cap_usd_minor if context["preference"] else None
    return cap is not None and amount > cap


# Cart


def run_cart(task, step, context):
    ranked = _ranked(context)
    if not ranked:
        return StepResult("SKIPPED", "Nothing to add: no option matched the request.", level="WARNING")
    connections = {str(c.pk): c for c in context["connections"]}
    candidate = None
    for offer in ranked:
        if offer["source"] == FINOVA_CATALOG and offer.get("catalog_item_id"):
            candidate = (offer, None)
            break
        connection = connections.get(offer.get("connection_id"))
        if connection and connection.allows("cart.write"):
            candidate = (offer, connection)
            break
    if candidate is None:
        return StepResult(
            "SKIPPED", "The matching stores don't allow the assistant to add to your cart. "
            "Turn on “Add items to your cart” for a store in Connections, then run the task again.", level="WARNING",
        )
    offer, connection = candidate
    if _cap_exceeded(context, offer["price_usd_minor"]):
        return StepResult("SKIPPED", f"{offer['title']} costs {usd(offer['price_usd_minor'])}, above your spending cap. Nothing was added.", level="WARNING")
    note = "" if offer is ranked[0] else f" (the top option, {ranked[0]['title']}, is at a store without cart permission)"
    snapshot = {
        "sku": offer["sku"], "title": offer["title"], "quantity": 1,
        "unit_price_usd_minor": offer["price_usd_minor"], "total_usd_minor": offer["price_usd_minor"],
        "source": offer["source"], "source_name": offer["source_name"],
        "budget": (context["intent"].get("max_price") or {}).get("text", ""),
        "simulated": bool(connection and connection.spec.sandbox),
    }
    if connection is None:
        snapshot["catalog_item_id"] = offer["catalog_item_id"]
        action = ApprovalRequest.Action.PROPOSAL_CREATE
        message = f"Ready to prepare a Finova purchase proposal for {offer['title']}{note}. Waiting for your approval."
    else:
        action = ApprovalRequest.Action.CART_ADD
        message = f"Ready to add {offer['title']} ({usd(offer['price_usd_minor'])}) to your {connection.spec.name} cart{note}. Waiting for your approval."
    return StepResult("AWAITING_APPROVAL", message, approval={"action": action, "snapshot": snapshot, "connection": connection})


# Checkout


def _executed_cart(context):
    for step in reversed(_prior(context, "cart")):
        if step.status == TaskStep.Status.DONE:
            return step
    return None


def run_checkout(task, step, context):
    cart_step = _executed_cart(context)
    if cart_step is None:
        return StepResult("SKIPPED", "Checkout skipped because nothing was added to a cart.", level="WARNING")
    if cart_step.output.get("action") == ApprovalRequest.Action.PROPOSAL_CREATE:
        return StepResult("SKIPPED", "Finova catalog purchases are confirmed on their proposal page.", cart_step.output)
    connection = Connection.objects.filter(pk=cart_step.connection_id).first()
    if connection is None or not connection.allows("order.place"):
        name = connection.spec.name if connection else "the store"
        return StepResult("SKIPPED", f"Turn on “Place orders” for {name} in Connections to let the assistant prepare checkout.", level="WARNING")
    with use_connection(connection, "order.place") as (adapter, token):
        lines = adapter.get_cart(token, scope="order.place")
    if not lines:
        return StepResult("SKIPPED", "The cart is empty, so there is nothing to check out.", level="WARNING")
    total = sum(line["total_usd_minor"] for line in lines)
    if _cap_exceeded(context, total):
        return StepResult("SKIPPED", f"The cart total {usd(total)} is above your spending cap. No order was prepared.", level="WARNING")
    snapshot = {
        "lines": lines, "total_usd_minor": total, "source": connection.provider, "source_name": connection.spec.name,
        "simulated": connection.spec.sandbox,
    }
    return StepResult(
        "AWAITING_APPROVAL", f"Ready to place the {connection.spec.name} order for {usd(total)}. Waiting for your approval.",
        approval={"action": ApprovalRequest.Action.ORDER_PLACE, "snapshot": snapshot, "connection": connection},
    )


# Booking


def run_booking(task, step, context):
    ranked = _ranked(context)
    connections = {str(c.pk): c for c in context["connections"]}
    for offer in ranked:
        connection = connections.get(offer.get("connection_id"))
        if connection and connection.allows("booking.hold"):
            if _cap_exceeded(context, offer["price_usd_minor"]):
                return StepResult("SKIPPED", f"{offer['title']} costs {usd(offer['price_usd_minor'])}, above your spending cap.", level="WARNING")
            snapshot = {
                "sku": offer["sku"], "title": offer["title"], "unit_price_usd_minor": offer["price_usd_minor"],
                "total_usd_minor": offer["price_usd_minor"], "quantity": 1, "source": offer["source"],
                "source_name": offer["source_name"], "simulated": connection.spec.sandbox,
            }
            return StepResult(
                "AWAITING_APPROVAL", f"Ready to hold {offer['title']} at {connection.spec.name} for {usd(offer['price_usd_minor'])}. Waiting for your approval.",
                approval={"action": ApprovalRequest.Action.BOOKING_HOLD, "snapshot": snapshot, "connection": connection},
            )
    if not ranked:
        return StepResult("SKIPPED", "Nothing to book: no option matched the request.", level="WARNING")
    return StepResult("SKIPPED", "Turn on “Hold bookings” for a travel or hotel connection to let the assistant prepare a booking.", level="WARNING")


# Email and calendar


def run_email(task, step, context):
    connection = _connection(step)
    with use_connection(connection, "email.read") as (adapter, token):
        found = adapter.search_messages(token, query=context["intent"]["query"] or "order")
    return StepResult("DONE", f"Found {len(found)} matching email{'s' if len(found) != 1 else ''}.", {"messages": found}, level="SUCCESS")


def run_calendar(task, step, context):
    connection = _connection(step)
    with use_connection(connection, "calendar.read") as (adapter, token):
        events = adapter.upcoming_events(token)
    return StepResult("DONE", f"You have {len(events)} upcoming event{'s' if len(events) != 1 else ''}.", {"events": events}, level="SUCCESS")


EVENT_TIME = re.compile(r"(\d{4}-\d{2}-\d{2})(?:\s*(?:at\s*)?(\d{1,2}:\d{2}))?")


def parse_event_start(text):
    match = EVENT_TIME.search(text)
    if not match:
        return None
    try:
        naive = datetime.strptime(f"{match.group(1)} {match.group(2) or '09:00'}", "%Y-%m-%d %H:%M")
    except ValueError:
        return None
    return timezone.make_aware(naive, timezone.get_current_timezone())


def run_calendar_create(task, step, context):
    connection = _connection(step)
    if not connection.allows("calendar.write"):
        return StepResult("SKIPPED", "Turn on “Create calendar events” for Google in Connections first.", level="WARNING")
    start = parse_event_start(task.request)
    if start is None or start <= timezone.now():
        return StepResult("FAILED", "Include a future date and time such as 2026-12-01 at 10:00.", level="ERROR")
    summary = EVENT_TIME.sub("", context["intent"]["summary"]).strip(" ,.") or "Finova reminder"
    snapshot = {"summary": summary[:200], "start": start.isoformat(), "duration_minutes": 30, "source": connection.provider,
                "source_name": connection.spec.name}
    return StepResult(
        "AWAITING_APPROVAL", f"Ready to add “{snapshot['summary']}” to your calendar. Waiting for your approval.",
        approval={"action": ApprovalRequest.Action.CALENDAR_CREATE, "snapshot": snapshot, "connection": connection},
    )


AGENTS = {
    "search": run_search,
    "compare": run_compare,
    "cart": run_cart,
    "checkout": run_checkout,
    "booking": run_booking,
    "email": run_email,
    "calendar": run_calendar,
    "calendar_create": run_calendar_create,
}
AGENT_LABELS = {
    "planner": "Planner", "search": "Search agent", "compare": "Comparison agent", "cart": "Cart agent",
    "checkout": "Checkout agent", "booking": "Booking agent", "email": "Email agent", "calendar": "Calendar agent",
    "calendar_create": "Calendar agent", "orchestrator": "Orchestrator",
}


# Approved actions


def execute_approved(approval):
    """Perform exactly what the owner approved, after re-checking live prices. Returns a result dict."""
    snapshot = approval.snapshot
    action = approval.action
    if action == ApprovalRequest.Action.PROPOSAL_CREATE:
        from apps.shopping.models import CatalogItem
        from apps.shopping.services import create_proposal

        item = CatalogItem.objects.filter(pk=snapshot.get("catalog_item_id"), in_stock=True).first()
        if item is None or item.price_minor != snapshot["unit_price_usd_minor"]:
            raise ValidationError("The catalog price or availability changed. Run the task again for a fresh quote.")
        proposal = create_proposal(owner=approval.owner, item=item, quantity=1)
        return {"action": action, "proposal_id": str(proposal.pk)}
    connection = approval.connection
    if connection is None or connection.status != Connection.Status.ACTIVE:
        raise ValidationError("The platform was disconnected. Reconnect it and run the task again.")
    capability = {
        ApprovalRequest.Action.CART_ADD: "cart.write",
        ApprovalRequest.Action.ORDER_PLACE: "order.place",
        ApprovalRequest.Action.BOOKING_HOLD: "booking.hold",
        ApprovalRequest.Action.CALENDAR_CREATE: "calendar.write",
    }[action]
    if not connection.allows(capability):
        raise PermissionDenied(f"{connection.spec.name} no longer allows the assistant to {CAPABILITIES[capability].label.lower()}.")
    with use_connection(connection, capability) as (adapter, token):
        if action in (ApprovalRequest.Action.CART_ADD, ApprovalRequest.Action.BOOKING_HOLD):
            live = adapter.quote(token, snapshot["sku"], scope=capability)
            if live["price_usd_minor"] != snapshot["unit_price_usd_minor"]:
                raise ValidationError(
                    f"The price changed from {usd(snapshot['unit_price_usd_minor'])} to {usd(live['price_usd_minor'])}. "
                    "Nothing was changed; run the task again to approve the new price."
                )
            if action == ApprovalRequest.Action.CART_ADD:
                result = adapter.add_to_cart(token, sku=snapshot["sku"], quantity=snapshot["quantity"])
            else:
                result = adapter.hold_booking(token, sku=snapshot["sku"])
        elif action == ApprovalRequest.Action.ORDER_PLACE:
            lines = adapter.get_cart(token, scope=capability)
            if lines != snapshot["lines"]:
                raise ValidationError("The cart changed after you reviewed it. Nothing was ordered; run the task again.")
            result = adapter.place_order(token)
        else:
            result = adapter.create_event(
                token, summary=snapshot["summary"], start=datetime.fromisoformat(snapshot["start"]),
                duration_minutes=snapshot["duration_minutes"],
            )
    return {"action": action, **result}
