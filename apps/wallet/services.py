from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection, transaction
from django.db.models import Q, Sum
from django.utils import timezone

from apps.audit.services import record_event
from security.authorization import require_activity_access

from .models import ChainWithdrawal, Currency, LedgerEntry, LedgerTransaction, Transfer, WalletAccount


WALLET_ASSET = Currency.USDT.value
SUPPORTED_CURRENCIES = (WALLET_ASSET,)
USDT_ONLY_MESSAGE = "Only USDT can be sent or received in the wallet."
DAILY_LIMITS = {WALLET_ASSET: 100_000}
STEP_UP_LIMITS = {WALLET_ASSET: 25_000}
# The ledger guard in migration 0011 allows this one cross-currency posting type.
CONVERSION_TRANSACTION_TYPE = "USD_USDT_CONVERSION"
MAX_BALANCE_MINOR = 9_223_372_036_854_775_807


def ensure_wallets(user):
    return [
        WalletAccount.objects.get_or_create(owner=user, currency=currency)[0]
        for currency in SUPPORTED_CURRENCIES
    ]


def legacy_wallets(user):
    """Older currency wallets that still hold funds. These are read-only."""
    return list(
        WalletAccount.objects.filter(owner=user)
        .exclude(currency=WALLET_ASSET)
        .filter(Q(balance_minor__gt=0) | Q(reserved_minor__gt=0))
        .order_by("currency")
    )


def transfer_limit_status(user):
    sent_by_currency = {
        row["currency"]: row["total"]
        for row in Transfer.objects.filter(
            sender=user, created_at__date=timezone.localdate()
        )
        .values("currency")
        .annotate(total=Sum("amount_minor"))
    }
    withdrawn_minor = (
        ChainWithdrawal.objects.filter(owner=user, created_at__date=timezone.localdate())
        .exclude(status=ChainWithdrawal.Status.FAILED)
        .aggregate(total=Sum("amount_minor"))["total"]
        or 0
    )
    # Task holds pay another user on release, so they share the limit; a refunded hold does not count.
    from apps.agentguard.models import ConditionalPayment

    held_minor = (
        ConditionalPayment.objects.filter(
            payer_account__owner=user, currency=WALLET_ASSET, created_at__date=timezone.localdate(),
        )
        .exclude(status=ConditionalPayment.Status.REFUNDED)
        .aggregate(total=Sum("amount_minor"))["total"]
        or 0
    )
    sent_by_currency[WALLET_ASSET] = sent_by_currency.get(WALLET_ASSET, 0) + withdrawn_minor + held_minor
    return {
        currency: {
            "currency": currency,
            "daily_limit_minor": None if user.is_superuser else limit,
            "sent_minor": sent_by_currency.get(currency, 0),
            "remaining_minor": (
                None
                if user.is_superuser
                else max(limit - sent_by_currency.get(currency, 0), 0)
            ),
        }
        for currency, limit in DAILY_LIMITS.items()
    }


@transaction.atomic
def post_transfer(*, sender, recipient, amount_minor, currency, idempotency_key, step_up_verified=False):
    require_activity_access(sender, verified_email=True)
    require_activity_access(recipient, verified_email=True)
    if sender == recipient:
        raise ValidationError("Sender and recipient must differ.")
    if currency not in SUPPORTED_CURRENCIES:
        raise ValidationError(USDT_ONLY_MESSAGE)
    if type(amount_minor) is not int or not 0 < amount_minor <= 9_000_000_000_000_000:
        raise ValidationError("Amount must be a positive integer in minor units.")
    if not isinstance(idempotency_key, str) or not idempotency_key.strip() or len(idempotency_key) > 80:
        raise ValidationError("A non-empty idempotency key of at most 80 characters is required.")

    # PostgreSQL advisory lock makes an idempotency key single-writer without a lock table.
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [idempotency_key])
    existing = Transfer.objects.filter(idempotency_key=idempotency_key).first()
    if existing:
        if (
            existing.sender_id != sender.id
            or existing.recipient_id != recipient.id
            or existing.amount_minor != amount_minor
            or existing.currency != currency
        ):
            raise ValidationError("Idempotency key was already used for another transfer.")
        return existing

    if amount_minor >= STEP_UP_LIMITS[currency] and not step_up_verified:
        raise PermissionDenied("Recent password verification is required for this amount.")
    for user in sorted((sender, recipient), key=lambda user: user.pk):
        WalletAccount.objects.get_or_create(owner=user, currency=currency)
    account_ids = sorted(
        WalletAccount.objects.filter(
            owner__in=(sender, recipient), currency=currency
        ).values_list("id", flat=True),
        key=str,
    )
    locked = {
        account.owner_id: account
        for account in WalletAccount.objects.select_for_update().filter(id__in=account_ids).order_by("pk")
    }
    sender_account = locked[sender.id]
    recipient_account = locked[recipient.id]
    if not sender_account.is_active or not recipient_account.is_active:
        raise PermissionDenied("Both wallets must be active.")
    # The sender wallet lock serializes the limit check across different request keys.
    remaining = transfer_limit_status(sender)[currency]["remaining_minor"]
    if remaining is not None and amount_minor > remaining:
        raise ValidationError("Daily transfer limit exceeded.")
    if recipient_account.balance_minor + amount_minor > MAX_BALANCE_MINOR:
        raise ValidationError("Recipient wallet cannot accept this amount.")
    if sender_account.balance_minor - sender_account.reserved_minor < amount_minor:
        raise ValidationError("Insufficient available funds.")

    ledger = LedgerTransaction.objects.create(
        transaction_type="TRANSFER",
        idempotency_key=f"transfer:{sender.id}:{idempotency_key}",
    )
    LedgerEntry.objects.bulk_create(
        [
            LedgerEntry(
                transaction=ledger,
                account=sender_account,
                direction=LedgerEntry.Direction.DEBIT,
                amount_minor=amount_minor,
                currency=currency,
            ),
            LedgerEntry(
                transaction=ledger,
                account=recipient_account,
                direction=LedgerEntry.Direction.CREDIT,
                amount_minor=amount_minor,
                currency=currency,
            ),
        ]
    )
    sender_account.balance_minor -= amount_minor
    recipient_account.balance_minor += amount_minor
    WalletAccount.objects.bulk_update((sender_account, recipient_account), ("balance_minor",))
    transfer = Transfer.objects.create(
        sender=sender,
        recipient=recipient,
        amount_minor=amount_minor,
        currency=currency,
        idempotency_key=idempotency_key,
        ledger_transaction=ledger,
    )
    record_event(actor=sender, action="transfer.posted", obj=transfer, outcome="SUCCESS")
    return transfer


@transaction.atomic
def convert_usd_to_usdt(*, owner):
    """Move an owner's available USD into USDT at 1:1. Reserved USD stays in place.

    Returns the converted minor units, or 0 when there is nothing to convert.
    """
    WalletAccount.objects.get_or_create(owner=owner, currency=WALLET_ASSET)
    accounts = {
        account.currency: account
        for account in WalletAccount.objects.select_for_update()
        .filter(owner=owner, currency__in=(Currency.USD, WALLET_ASSET))
        .order_by("pk")
    }
    usd = accounts.get(Currency.USD.value)
    usdt = accounts[WALLET_ASSET]
    if usd is None or not usd.is_active or not usdt.is_active:
        return 0
    amount_minor = usd.balance_minor - usd.reserved_minor
    if amount_minor <= 0:
        return 0
    if usdt.balance_minor + amount_minor > MAX_BALANCE_MINOR:
        raise ValidationError("USDT wallet cannot accept this amount.")

    previous = LedgerEntry.objects.filter(
        account=usd, transaction__transaction_type=CONVERSION_TRANSACTION_TYPE
    ).count()
    ledger = LedgerTransaction.objects.create(
        transaction_type=CONVERSION_TRANSACTION_TYPE,
        idempotency_key=f"usd-usdt:{usd.pk}:{previous}",
    )
    LedgerEntry.objects.bulk_create(
        [
            LedgerEntry(
                transaction=ledger,
                account=usd,
                direction=LedgerEntry.Direction.DEBIT,
                amount_minor=amount_minor,
                currency=Currency.USD,
            ),
            LedgerEntry(
                transaction=ledger,
                account=usdt,
                direction=LedgerEntry.Direction.CREDIT,
                amount_minor=amount_minor,
                currency=WALLET_ASSET,
            ),
        ]
    )
    usd.balance_minor -= amount_minor
    usdt.balance_minor += amount_minor
    WalletAccount.objects.bulk_update((usd, usdt), ("balance_minor",))
    record_event(
        actor=None,
        action="wallet.usd_converted_to_usdt",
        obj=ledger,
        outcome="SUCCESS",
        metadata={"owner_id": str(owner.pk), "amount_minor": amount_minor, "rate": "1:1"},
    )
    return amount_minor
