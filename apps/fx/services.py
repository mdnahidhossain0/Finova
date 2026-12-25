"""Exchange rates and country currencies for "about X in your local currency" estimates.

Money in Finova is USD/USDT. These rates are used only to show approximate local
equivalents and to reprice legacy BDT/CNY catalog data; they never move money.
Rates come from ExchangeRate-API (https://www.exchangerate-api.com), which requires
the attribution link in ATTRIBUTION wherever the rates are shown.
"""

import logging
import re
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from security.outbound import request_json_with_status

from .models import ExchangeRate

logger = logging.getLogger(__name__)

ATTRIBUTION = {"text": "Rates By Exchange Rate API", "url": "https://www.exchangerate-api.com"}
OPEN_ACCESS_URL = "https://open.er-api.com/v6/latest/USD"
KEYED_URL = "https://v6.exchangerate-api.com/v6/{key}/latest/USD"
ALLOWED_HOSTS = {"open.er-api.com", "v6.exchangerate-api.com"}
MAX_RESPONSE_BYTES = 200_000
CURRENCY_CODE = re.compile(r"^[A-Z]{3}$")
REFRESH_LOCK = "fx:refresh-queued"
# Babel territories that are not countries a user lives in.
NON_COUNTRY_TERRITORIES = {"EU", "EZ", "UN", "QO", "ZZ", "XA", "XB"}


class FxUnavailable(Exception):
    pass


def _provider_url():
    key = getattr(settings, "EXCHANGERATE_API_KEY", "")
    if key:
        if not re.fullmatch(r"[A-Za-z0-9]{8,64}", key):
            raise FxUnavailable("EXCHANGERATE_API_KEY has an unexpected format.")
        return KEYED_URL.format(key=key), "conversion_rates"
    return OPEN_ACCESS_URL, "rates"


def parse_rates(payload, rates_field):
    """Validate a provider payload and return ({currency: Decimal}, provider_updated_at)."""
    if not isinstance(payload, dict) or payload.get("result") != "success" or payload.get("base_code") != "USD":
        raise FxUnavailable("The exchange rate provider returned an error.")
    raw = payload.get(rates_field)
    updated = payload.get("time_last_update_unix")
    if not isinstance(raw, dict) or not isinstance(updated, int):
        raise FxUnavailable("The exchange rate response is incomplete.")
    rates = {}
    for code, value in raw.items():
        if not isinstance(code, str) or not CURRENCY_CODE.match(code) or isinstance(value, bool):
            continue
        try:
            rate = Decimal(str(value))
        except (InvalidOperation, ValueError):
            continue
        if rate.is_finite() and Decimal("0") < rate < Decimal("1000000000"):
            rates[code] = rate.quantize(Decimal("0.0000000001"))
    if rates.get("USD") != Decimal("1.0000000000"):
        raise FxUnavailable("The exchange rate response is not based on USD.")
    return rates, datetime.fromtimestamp(updated, tz=UTC)


def refresh_rates():
    """Fetch the latest USD rates and store them. Returns the number of currencies saved."""
    url, field = _provider_url()
    try:
        status, payload = request_json_with_status(
            "GET", url, headers={}, allowed_hosts=ALLOWED_HOSTS,
            timeout=getattr(settings, "FX_TIMEOUT_SECONDS", 10), max_bytes=MAX_RESPONSE_BYTES,
        )
    except (OSError, ValueError) as exc:
        raise FxUnavailable("The exchange rate provider could not be reached.") from exc
    if status != 200:
        raise FxUnavailable(f"The exchange rate provider answered with HTTP {status}.")
    rates, provider_updated_at = parse_rates(payload, field)
    now = timezone.now()
    with transaction.atomic():
        for code, rate in rates.items():
            ExchangeRate.objects.update_or_create(
                currency=code,
                defaults={"per_usd": rate, "provider_updated_at": provider_updated_at, "fetched_at": now},
            )
    return len(rates)


def _max_age():
    return timedelta(hours=getattr(settings, "FX_MAX_AGE_HOURS", 26))


def ensure_fresh():
    """Queue one background refresh when rates are missing or older than FX_MAX_AGE_HOURS."""
    if not getattr(settings, "FX_AUTO_REFRESH", True):
        return
    latest = ExchangeRate.objects.order_by("-fetched_at").values_list("fetched_at", flat=True).first()
    if latest and latest > timezone.now() - _max_age():
        return
    if not cache.add(REFRESH_LOCK, True, timeout=600):
        return
    from .tasks import refresh_fx_rates

    try:
        refresh_fx_rates.apply_async(retry=False)
    except Exception:
        logger.warning("Could not queue the exchange rate refresh")


def get_rate(currency):
    if not currency or currency == "USD":
        return None
    ensure_fresh()
    return ExchangeRate.objects.filter(currency=currency).first()


# Countries


def _babel():
    from babel import Locale
    from babel.numbers import get_territory_currencies

    return Locale("en"), get_territory_currencies


def country_currency(country_code):
    """The legal tender of a country today (ISO 4217), or "" when unknown."""
    if not country_code:
        return ""
    _, get_territory_currencies = _babel()
    try:
        currencies = get_territory_currencies(country_code.upper(), timezone.localdate(), tender=True)
    except Exception:
        return ""
    return currencies[0] if currencies else ""


def countries():
    """[{code, name, currency}] sorted by name, for the country picker."""
    cached = cache.get("fx:countries:v1")
    if cached:
        return cached
    locale, _ = _babel()
    items = []
    for code, name in locale.territories.items():
        if len(code) == 2 and code.isalpha() and code not in NON_COUNTRY_TERRITORIES:
            currency = country_currency(code)
            if currency:
                items.append({"code": code, "name": name, "currency": currency})
    items.sort(key=lambda item: item["name"])
    cache.set("fx:countries:v1", items, timeout=24 * 3600)
    return items


def country_name(country_code):
    if not country_code:
        return ""
    locale, _ = _babel()
    return locale.territories.get(country_code.upper(), "")


# Conversions


def currency_digits(currency):
    from babel.numbers import get_currency_precision

    try:
        return get_currency_precision(currency)
    except Exception:
        return 2


def usd_minor_to_local(amount_minor, rate):
    """USD cents to a local Decimal amount, rounded to the currency's usual digits."""
    digits = currency_digits(rate.currency)
    amount = (Decimal(amount_minor) / 100) * rate.per_usd
    return amount.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)


def local_minor_to_usd_minor(amount_minor, rate):
    """A legacy local amount in minor units (2 decimals) to USD cents."""
    usd = (Decimal(amount_minor) / 100) / rate.per_usd
    return int((usd * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def format_local(amount, currency):
    """"124,461.10 BDT": the same shape the mobile app shows."""
    digits = max(-amount.as_tuple().exponent, 0)
    return f"{amount:,.{digits}f} {currency}"


def local_context(user):
    """What a page needs to show estimates for this user, or None when not applicable."""
    profile = getattr(user, "profile", None)
    country = getattr(profile, "country", "") if profile else ""
    currency = country_currency(country)
    rate = get_rate(currency) if currency and currency != "USD" else None
    if rate is None:
        return None
    return {
        "country": country,
        "currency": currency,
        "per_usd": rate.per_usd,
        "provider_updated_at": rate.provider_updated_at,
        "rate": rate,
    }


def estimate(amount_minor, context):
    """'about 1,234.56 BDT' style estimate for a USD/USDT amount, or "" without a rate."""
    if not context or amount_minor is None:
        return ""
    return format_local(usd_minor_to_local(amount_minor, context["rate"]), context["currency"])
