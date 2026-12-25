import base64
import binascii
import hashlib
import hmac
from calendar import Calendar
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db.models import Q, Sum
from django.utils import timezone

from .fireblocks import is_configured
from .models import LedgerEntry, RiskAddress, WalletAccount
from .networks import (
    WALLET_NETWORKS,
    address_has_checksum,
    is_token_contract,
    is_valid_address,
    ton_payload,
)


def format_minor(amount_minor, currency):
    return f"{amount_minor // 100:,}.{amount_minor % 100:02d} {currency}"


def build_portfolio(wallets):
    rows = []
    since = timezone.now() - timedelta(days=30)
    for wallet in wallets:
        available_minor = wallet.balance_minor - wallet.reserved_minor
        reserved_percent = round((wallet.reserved_minor / wallet.balance_minor) * 100) if wallet.balance_minor else 0
        activity = wallet.entries.filter(created_at__gte=since).aggregate(
            incoming=Sum("amount_minor", filter=Q(direction=LedgerEntry.Direction.CREDIT)),
            outgoing=Sum("amount_minor", filter=Q(direction=LedgerEntry.Direction.DEBIT)),
        )
        incoming_minor = activity["incoming"] or 0
        outgoing_minor = activity["outgoing"] or 0
        rows.append(
            {
                "currency": wallet.currency,
                "balance": format_minor(wallet.balance_minor, wallet.currency),
                "available": format_minor(available_minor, wallet.currency),
                "reserved": format_minor(wallet.reserved_minor, wallet.currency),
                "reserved_percent": reserved_percent,
                "has_balance": wallet.balance_minor > 0,
                "incoming_30d": format_minor(incoming_minor, wallet.currency),
                "outgoing_30d": format_minor(outgoing_minor, wallet.currency),
                "net_30d": format_minor(abs(incoming_minor - outgoing_minor), wallet.currency),
                "net_direction": "up" if incoming_minor >= outgoing_minor else "down",
            }
        )
    funded = [row["currency"] for row in rows if row["has_balance"]]
    insights = []
    if not funded:
        insights.append({"level": "INFO", "title": "No funded balances", "detail": "Portfolio analytics will become more useful after a wallet receives funds."})
    else:
        insights.append({"level": "GOOD", "title": f"{len(funded)} funded wallet{'s' if len(funded) != 1 else ''}", "detail": f"Active balances: {', '.join(funded)}. Older currency balances are read-only and analyzed separately."})
    if any(row["reserved_percent"] for row in rows):
        insights.append({"level": "WARN", "title": "Funds are reserved", "detail": "Reserved balances are excluded from affordability calculations."})
    declining = [row["currency"] for row in rows if row["net_direction"] == "down"]
    if declining:
        insights.append({"level": "WARN", "title": "30-day outflow is higher", "detail": f"Outgoing activity exceeds incoming activity for {', '.join(declining)}. Review the recent ledger before making a large purchase."})
    elif funded:
        insights.append({"level": "GOOD", "title": "30-day cash flow is stable", "detail": "Incoming activity is at least as high as outgoing activity across funded currencies."})
    insights.append({"level": "INFO", "title": "USDT wallet", "detail": "USDT is the only asset you can send or receive. It is never combined with older currency balances."})
    return rows, insights


def analyze_affordability(*, user, amount_minor, currency, safety_buffer_percent=20):
    account = WalletAccount.objects.get(owner=user, currency=currency, is_active=True)
    available_minor = account.balance_minor - account.reserved_minor
    affordable = user.is_verified and amount_minor <= available_minor
    remaining_minor = max(available_minor - amount_minor, 0)
    buffer_minor = round(available_minor * safety_buffer_percent / 100)
    safe_budget_minor = max(available_minor - buffer_minor, 0)
    within_safe_budget = amount_minor <= safe_budget_minor
    usage_percent = round((amount_minor / available_minor) * 100) if available_minor else 0
    warnings = []
    if not user.is_verified:
        warnings.append("Verify your email before authorizing a financial action.")
    if amount_minor > available_minor:
        warnings.append(f"The purchase exceeds available funds by {format_minor(amount_minor - available_minor, currency)}.")
    elif available_minor and amount_minor / available_minor >= 0.8:
        warnings.append("This purchase would use at least 80% of the currently available balance.")
    if affordable and not within_safe_budget:
        warnings.append(f"This is affordable, but it exceeds your {safety_buffer_percent}% safety-buffer target.")
    if account.reserved_minor:
        warnings.append(f"{format_minor(account.reserved_minor, currency)} is reserved and cannot be spent.")
    return {
        "affordable": affordable,
        "amount": format_minor(amount_minor, currency),
        "available": format_minor(available_minor, currency),
        "remaining": format_minor(remaining_minor, currency),
        "safe_budget": format_minor(safe_budget_minor, currency),
        "buffer": format_minor(buffer_minor, currency),
        "within_safe_budget": within_safe_budget,
        "usage_percent": usage_percent,
        "warnings": warnings,
    }


def _address_rules(network, address):
    rules = RiskAddress.objects.filter(network=network, is_active=True)
    if network == RiskAddress.Network.POLYGON:
        return rules.filter(address__iexact=address)
    if network != RiskAddress.Network.TON or not is_valid_address(network, address):
        return rules.filter(address=address)
    payload = ton_payload(address)
    raw = f"{int.from_bytes(payload[:1], signed=True)}:{payload[1:].hex()}"
    aliases = [address]
    for flags in (0x11, 0x51, 0x91, 0xD1):
        body = bytes([flags]) + payload
        encoded = body + binascii.crc_hqx(body, 0).to_bytes(2, "big")
        aliases.extend((base64.b64encode(encoded).decode(), base64.urlsafe_b64encode(encoded).decode()))
    return rules.filter(Q(address__in=aliases) | Q(address__iexact=raw))


def assess_external_transaction(*, network, destination, amount, available_minor=None):
    config = WALLET_NETWORKS.get(network)
    if config is None:
        raise ValidationError("USDT can only be sent on TON or Polygon.")
    findings = []
    checks = []
    risk_score = 12
    valid_address = is_valid_address(network, destination)
    if not valid_address:
        findings.append({"severity": "BLOCK", "title": "Invalid destination format", "detail": f"The address failed {config.name} format, checksum, or mainnet checks."})
        checks.append({"state": "BLOCK", "label": "Address format", "detail": f"Invalid {config.name} address structure"})
        risk_score = 100
    elif is_token_contract(network, destination):
        findings.append({"severity": "BLOCK", "title": "Token contract address", "detail": "This is the USDT contract, not a wallet. Funds sent here can be lost."})
        checks.append({"state": "BLOCK", "label": "Address format", "detail": "Destination is the USDT token contract"})
        risk_score = 100
    else:
        detail = f"Valid {config.name} address and checksum" if address_has_checksum(network, destination) else f"Valid {config.name} structure; this format has no checksum"
        checks.append({"state": "PASS", "label": "Address format", "detail": detail})

    rule = _address_rules(network, destination).order_by("risk_level").first()
    if rule:
        severity = "BLOCK" if rule.risk_level == RiskAddress.RiskLevel.HIGH else "REVIEW"
        findings.append({"severity": severity, "title": f"{rule.risk_level.title()}-risk address match", "detail": rule.reason})
        checks.append({"state": severity, "label": "Local watchlist", "detail": rule.reason})
        risk_score = max(risk_score, 95 if severity == "BLOCK" else 65)
    else:
        checks.append({"state": "PASS", "label": "Local watchlist", "detail": "No active local rule matched"})

    if available_minor is not None:
        if int(amount * 100) > available_minor:
            findings.append({"severity": "BLOCK", "title": "Insufficient balance", "detail": "This amount is more than your available USDT."})
            checks.append({"state": "BLOCK", "label": "Available balance", "detail": "Amount is more than your available USDT"})
            risk_score = max(risk_score, 95)
        else:
            checks.append({"state": "PASS", "label": "Available balance", "detail": "Amount is within your available USDT"})

    if amount >= Decimal("10000"):
        findings.append({"severity": "REVIEW", "title": "High-value transfer", "detail": "Transfers of 10,000 USDT or more require enhanced review before signing."})
        checks.append({"state": "REVIEW", "label": "Amount policy", "detail": "Enhanced review threshold reached"})
        risk_score = min(100, risk_score + 25)
    else:
        checks.append({"state": "PASS", "label": "Amount policy", "detail": "Below the 10,000 USDT review threshold"})

    custody_ready = is_configured(network)
    if custody_ready:
        checks.append({"state": "PENDING", "label": "Compliance screening", "detail": "Runs in Fireblocks when screening is enabled for the workspace"})
        checks.append({"state": "PASS", "label": "Custody provider", "detail": "Fireblocks is connected for this network"})
    else:
        checks.append({"state": "PENDING", "label": "Live compliance provider", "detail": "Required before signing; provider is not connected"})
        checks.append({"state": "PENDING", "label": "Custody provider", "detail": "Required before funds can leave the wallet; provider is not connected"})

    findings.append({"severity": "INFO", "title": "Network must match", "detail": config.wrong_network_warning})
    findings.append({"severity": "INFO", "title": "Transaction is irreversible", "detail": "A confirmed blockchain transfer cannot be cancelled or recalled by Finova."})

    blocked = not valid_address or any(item["severity"] == "BLOCK" for item in findings)
    needs_review = any(item["severity"] == "REVIEW" for item in findings)
    status = "BLOCKED" if blocked else "REVIEW" if needs_review else "PASS"
    recommendation = {
        "BLOCKED": ("Stop this transfer", "Do not send to this destination. Correct the problem shown below."),
        "REVIEW": ("Manual review required", "Confirm the recipient and source of funds before this transfer can proceed."),
        "PASS": ("Local checks passed", "Review the details and confirm with your password." if custody_ready else "The address, watchlist, and amount checks passed. Sending still needs a connected custody provider."),
    }[status]
    return {
        "status": status,
        "risk_score": risk_score,
        "risk_label": "Critical" if status == "BLOCKED" else "Elevated" if status == "REVIEW" else "Low",
        "recommendation_title": recommendation[0],
        "recommendation_detail": recommendation[1],
        "network": network,
        "network_name": config.name,
        "token_standard": config.token_standard,
        "fee_estimate": config.fee_estimate,
        "amount": f"{amount:,.6f}".rstrip("0").rstrip(".") + " USDT",
        "destination_masked": f"{destination[:8]}…{destination[-6:]}" if len(destination) > 16 else destination,
        "findings": findings,
        "checks": checks,
        "broadcast": False,
        "custody_ready": custody_ready,
    }


def destination_fingerprint(destination):
    return hmac.new(settings.SECRET_KEY.encode(), destination.encode(), hashlib.sha256).hexdigest()


def build_activity_calendar(*, user, month_value=None):
    today = timezone.localdate()
    try:
        year, month = (int(value) for value in month_value.split("-", 1))
        selected = today.replace(year=year, month=month, day=1)
    except (AttributeError, TypeError, ValueError):
        selected = today.replace(day=1)
    if selected.month == 12:
        next_month = selected.replace(year=selected.year + 1, month=1)
    else:
        next_month = selected.replace(month=selected.month + 1)
    previous_month = (selected - timedelta(days=1)).replace(day=1)

    events_by_day = {}
    entries = LedgerEntry.objects.filter(
        account__owner=user,
        created_at__date__gte=selected,
        created_at__date__lt=next_month,
    ).select_related("transaction", "account")
    for entry in entries:
        day = timezone.localtime(entry.created_at).date()
        transaction_type = entry.transaction.transaction_type
        if transaction_type == "TRANSFER":
            label = "Sent" if entry.direction == LedgerEntry.Direction.DEBIT else "Received"
        elif transaction_type == "CONDITIONAL_RELEASE":
            label = "Payment" if entry.direction == LedgerEntry.Direction.DEBIT else "Received"
        elif transaction_type == "USD_USDT_CONVERSION":
            label = "Converted"
        else:
            label = "Debit" if entry.direction == LedgerEntry.Direction.DEBIT else "Deposit"
        events_by_day.setdefault(day, []).append(
            {
                "label": label,
                "amount": format_minor(entry.amount_minor, entry.currency),
                "direction": "out" if entry.direction == LedgerEntry.Direction.DEBIT else "in",
            }
        )

    from apps.shopping.models import Proposal

    proposals = Proposal.objects.filter(
        owner=user,
        status=Proposal.Status.APPROVED,
        approved_at__date__gte=selected,
        approved_at__date__lt=next_month,
    )
    for proposal in proposals:
        day = timezone.localtime(proposal.approved_at).date()
        events_by_day.setdefault(day, []).append(
            {
                "label": "Purchase planned",
                "amount": format_minor(proposal.snapshot["total_minor"], proposal.snapshot["currency"]),
                "direction": "planned",
            }
        )

    weeks = []
    for week in Calendar(firstweekday=0).monthdatescalendar(selected.year, selected.month):
        weeks.append(
            [
                {
                    "date": day,
                    "in_month": day.month == selected.month,
                    "is_today": day == today,
                    "events": events_by_day.get(day, []),
                }
                for day in week
            ]
        )
    return {
        "label": selected.strftime("%B %Y"),
        "value": selected.strftime("%Y-%m"),
        "previous": previous_month.strftime("%Y-%m"),
        "next": next_month.strftime("%Y-%m"),
        "weeks": weeks,
    }
