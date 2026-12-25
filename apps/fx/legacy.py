"""Helpers for the one-time BDT/CNY to USD repricing migrations (shopping 0005, budgets 0004)."""

from decimal import ROUND_HALF_UP, Decimal


class MissingRates(RuntimeError):
    pass


def rates_for(ExchangeRate, currencies):
    """{currency: per_usd} for every needed currency, fetching live rates once if any are missing."""
    currencies = {code for code in currencies if code != "USD"}
    if not currencies:
        return {}
    found = dict(ExchangeRate.objects.filter(currency__in=currencies).values_list("currency", "per_usd"))
    if set(found) != currencies:
        from apps.fx.services import FxUnavailable, refresh_rates

        try:
            refresh_rates()
        except FxUnavailable as exc:
            raise MissingRates(
                f"Exchange rates for {', '.join(sorted(currencies - set(found)))} are needed to convert old prices to USD. "
                "Run `python manage.py migrate fx` and `python manage.py refresh_fx_rates`, then migrate again."
            ) from exc
        found = dict(ExchangeRate.objects.filter(currency__in=currencies).values_list("currency", "per_usd"))
    missing = currencies - set(found)
    if missing:
        raise MissingRates(f"The FX provider has no rate for {', '.join(sorted(missing))}.")
    return found


def to_usd_minor(amount_minor, per_usd):
    """Local minor units (2 decimals) to USD cents, at least 1 cent for a positive amount."""
    if amount_minor is None:
        return None
    usd_minor = int(((Decimal(amount_minor) / Decimal(per_usd))).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return max(usd_minor, 1) if amount_minor > 0 else usd_minor
