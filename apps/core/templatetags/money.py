from django import template

register = template.Library()


@register.filter
def minor_amount(value):
    """Format integer minor units without floating point or implicit FX conversion."""
    try:
        amount = int(value)
    except (TypeError, ValueError):
        return "—"
    sign = "−" if amount < 0 else ""
    amount = abs(amount)
    return f"{sign}{amount // 100:,}.{amount % 100:02d}"


@register.filter
def code_label(value):
    """Turn a stored code such as WALLET_TRANSFER or policy.allowed into readable text."""
    text = str(value or "").replace("_", " ").replace(".", " ").strip()
    return text[:1].upper() + text[1:].lower()


@register.filter
def local_estimate(value, fx_local):
    """USD/USDT minor units to an approximate local amount, e.g. "BDT 1,234.50". Empty without a rate."""
    from apps.fx.services import estimate

    if not fx_local:
        return ""
    try:
        amount = int(value)
    except (TypeError, ValueError):
        return ""
    return estimate(amount, fx_local)


@register.filter
def legacy_usd(wallet):
    """USD equivalent of an older BDT/CNY wallet balance, e.g. "45.12 USD". Empty without a rate."""
    from apps.fx.services import get_rate, local_minor_to_usd_minor

    rate = get_rate(getattr(wallet, "currency", ""))
    if rate is None:
        return ""
    usd_minor = local_minor_to_usd_minor(wallet.balance_minor, rate)
    return f"{minor_amount(usd_minor)} USD"
