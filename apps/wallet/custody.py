"""Fireblocks-backed USDT deposits and withdrawals, settled through the ledger."""

import logging
import uuid
from decimal import ROUND_DOWN, Decimal, InvalidOperation

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection, transaction

from apps.audit.services import record_event
from security.authorization import require_activity_access

from .fireblocks import (
    FireblocksRejected,
    FireblocksUnavailable,
    asset_id,
    get_client,
    is_configured,
    network_for_asset,
)
from .intelligence import assess_external_transaction
from .models import (
    ChainDeposit,
    ChainWithdrawal,
    CustodyVault,
    DepositAddress,
    LedgerEntry,
    LedgerTransaction,
    WalletAccount,
)
from .networks import ton_payload
from .services import MAX_BALANCE_MINOR, STEP_UP_LIMITS, WALLET_ASSET, transfer_limit_status


logger = logging.getLogger(__name__)

CLEARING_EMAIL = "custody-clearing@system.agentwallet.invalid"
FEES_EMAIL = "custody-fees@system.agentwallet.invalid"
FAILED_STATUSES = {"FAILED", "CANCELLED", "BLOCKED", "REJECTED"}
FINAL_STATUSES = FAILED_STATUSES | {"COMPLETED"}
EXTERNAL_SOURCE_TYPES = {"UNKNOWN", "EXTERNAL_WALLET", "ONE_TIME_ADDRESS"}
CENT = Decimal("0.01")


def withdrawal_fee_minor():
    return settings.CUSTODY_WITHDRAWAL_FEE_MINOR


def format_amount(amount_minor):
    return f"{amount_minor // 100}.{amount_minor % 100:02d}"


def _system_wallet(email):
    users = get_user_model()
    user, created = users.objects.get_or_create(email=email, defaults={"is_active": False})
    if created:
        user.set_unusable_password()
        user.save(update_fields=["password"])
    return WalletAccount.objects.get_or_create(owner=user, currency=WALLET_ASSET, defaults={"is_system": True})[0]


def _lock_wallets(owner):
    wallet = WalletAccount.objects.get_or_create(owner=owner, currency=WALLET_ASSET)[0]
    clearing = _system_wallet(CLEARING_EMAIL)
    fees = _system_wallet(FEES_EMAIL)
    locked = {
        account.pk: account
        for account in WalletAccount.objects.select_for_update()
        .filter(pk__in=(wallet.pk, clearing.pk, fees.pk))
        .order_by("pk")
    }
    return locked[wallet.pk], locked[clearing.pk], locked[fees.pk]


def _post(transaction_type, key, entries):
    ledger = LedgerTransaction.objects.create(transaction_type=transaction_type, idempotency_key=key)
    LedgerEntry.objects.bulk_create(
        [
            LedgerEntry(transaction=ledger, account=account, direction=direction, amount_minor=amount, currency=WALLET_ASSET)
            for account, direction, amount in entries
            if amount
        ]
    )
    return ledger


def _flag_review(item, reason, *, tx_hash=""):
    item.status = item.Status.REVIEW
    item.failure_reason = reason
    item.tx_hash = tx_hash or item.tx_hash
    item.save()
    logger.critical("Custody record %s needs review: %s", item.pk, reason)
    record_event(actor=None, action="custody.review_required", obj=item, outcome="REVIEW", reason_code=reason[:60])


def _transaction_amount(data):
    raw = (data.get("amountInfo") or {}).get("amount", data.get("amount"))
    try:
        amount = Decimal(str(raw))
    except (InvalidOperation, ValueError):
        return None
    return amount if amount.is_finite() and amount > 0 else None


def _same_address(network, left, right):
    if network == "POLYGON":
        return left.lower() == right.lower()
    try:
        return ton_payload(left) == ton_payload(right)
    except ValueError:
        return left == right


# Deposit addresses


def deposit_address_for(user, network):
    require_activity_access(user, verified_email=True)
    if not is_configured(network):
        raise ValidationError("Deposits are not available on this network yet.")
    existing = DepositAddress.objects.filter(owner=user, network=network).first()
    if existing:
        return existing
    client = get_client()
    vault = CustodyVault.objects.filter(owner=user).first()
    if vault is None:
        vault_id = str(client.create_vault(user.pk).get("id") or "")
        if not vault_id:
            raise FireblocksUnavailable("Fireblocks did not return a vault.")
        vault = CustodyVault.objects.get_or_create(owner=user, defaults={"vault_id": vault_id})[0]
    asset = asset_id(network)
    try:
        wallet = client.activate_asset(vault.vault_id, asset)
    except FireblocksRejected:
        # The asset may already be active from an earlier attempt.
        addresses = client.vault_addresses(vault.vault_id, asset)
        wallet = addresses[0] if addresses else {}
    address = str(wallet.get("address") or "")
    if not address:
        raise FireblocksUnavailable("Fireblocks did not return a deposit address.")
    item, created = DepositAddress.objects.get_or_create(
        owner=user, network=network, defaults={"vault": vault, "address": address, "tag": str(wallet.get("tag") or "")},
    )
    if created:
        record_event(actor=user, action="custody.deposit_address_created", obj=item, outcome="SUCCESS")
    return item


# Withdrawals


def _enqueue_withdrawal(withdrawal_id):
    from .tasks import submit_chain_withdrawal

    try:
        submit_chain_withdrawal.delay(str(withdrawal_id))
    except Exception:
        # The withdrawal stays pending, and reconcile_custody submits it later.
        logger.exception("Could not queue withdrawal %s", withdrawal_id)


@transaction.atomic
def request_withdrawal(*, owner, network, destination, amount_minor, idempotency_key, step_up_verified=False):
    require_activity_access(owner, verified_email=True)
    if not is_configured(network):
        raise ValidationError("Sending is not available on this network yet.")
    if type(amount_minor) is not int or not settings.CUSTODY_MIN_WITHDRAWAL_MINOR <= amount_minor <= 9_000_000_000_000_000:
        raise ValidationError(f"The minimum withdrawal is {format_amount(settings.CUSTODY_MIN_WITHDRAWAL_MINOR)} USDT.")
    if not isinstance(idempotency_key, str) or not idempotency_key.strip() or len(idempotency_key) > 80:
        raise ValidationError("A valid request key is required.")
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 1))", [idempotency_key])
    existing = ChainWithdrawal.objects.filter(idempotency_key=idempotency_key).first()
    if existing:
        if (existing.owner_id, existing.network, existing.destination, existing.amount_minor) != (
            owner.pk, network, destination, amount_minor,
        ):
            raise ValidationError("This request key was already used for another withdrawal.")
        return existing
    if amount_minor >= STEP_UP_LIMITS[WALLET_ASSET] and not step_up_verified:
        raise PermissionDenied("Recent password verification is required for this amount.")

    wallet = _lock_wallets(owner)[0]
    if not wallet.is_active:
        raise PermissionDenied("Your wallet must be active.")
    fee_minor = withdrawal_fee_minor()
    total_minor = amount_minor + fee_minor
    available_minor = wallet.balance_minor - wallet.reserved_minor
    assessment = assess_external_transaction(
        network=network,
        destination=destination,
        amount=Decimal(amount_minor) / 100,
        available_minor=available_minor - fee_minor,
    )
    if assessment["status"] != "PASS":
        problem = next(item for item in assessment["findings"] if item["severity"] in ("BLOCK", "REVIEW"))
        raise ValidationError(problem["detail"])
    remaining = transfer_limit_status(owner)[WALLET_ASSET]["remaining_minor"]
    if remaining is not None and amount_minor > remaining:
        raise ValidationError("Daily transfer limit exceeded.")

    wallet.reserved_minor += total_minor
    wallet.save(update_fields=["reserved_minor"])
    withdrawal = ChainWithdrawal.objects.create(
        owner=owner,
        network=network,
        destination=destination,
        amount_minor=amount_minor,
        fee_minor=fee_minor,
        idempotency_key=idempotency_key,
    )
    record_event(actor=owner, action="custody.withdrawal_requested", obj=withdrawal, outcome="SUCCESS")
    transaction.on_commit(lambda: _enqueue_withdrawal(withdrawal.pk))
    return withdrawal


def _release_reservation(withdrawal, reason):
    wallet = _lock_wallets(withdrawal.owner)[0]
    wallet.reserved_minor -= withdrawal.total_minor
    wallet.save(update_fields=["reserved_minor"])
    withdrawal.status = ChainWithdrawal.Status.FAILED
    withdrawal.failure_reason = reason
    withdrawal.save()
    record_event(actor=None, action="custody.withdrawal_failed", obj=withdrawal, outcome="FAILED", reason_code=reason[:60])


@transaction.atomic
def _attach_provider_transaction(withdrawal_id, provider_tx_id):
    withdrawal = ChainWithdrawal.objects.select_for_update().get(pk=withdrawal_id)
    if withdrawal.provider_tx_id:
        return withdrawal
    withdrawal.provider_tx_id = provider_tx_id
    if withdrawal.status == ChainWithdrawal.Status.PENDING:
        withdrawal.status = ChainWithdrawal.Status.SUBMITTED
    withdrawal.save()
    return withdrawal


@transaction.atomic
def _fail_if_pending(withdrawal_id, reason):
    withdrawal = ChainWithdrawal.objects.select_for_update().get(pk=withdrawal_id)
    if withdrawal.status == ChainWithdrawal.Status.PENDING:
        _release_reservation(withdrawal, reason)
    return withdrawal


def submit_withdrawal(withdrawal_id):
    """Send a pending withdrawal once. The withdrawal ID stops Fireblocks sending it twice."""
    withdrawal = ChainWithdrawal.objects.get(pk=withdrawal_id)
    if withdrawal.status != ChainWithdrawal.Status.PENDING:
        return withdrawal
    if not is_configured(withdrawal.network):
        raise FireblocksUnavailable("Fireblocks is not configured for this network.")
    client = get_client()
    external_id = str(withdrawal.pk)
    try:
        response = client.create_withdrawal(
            external_id=external_id,
            network=withdrawal.network,
            destination=withdrawal.destination,
            amount=format_amount(withdrawal.amount_minor),
        )
    except FireblocksRejected:
        # A refused retry may mean the first attempt already reached Fireblocks.
        try:
            response = client.transaction_by_external_id(external_id)
        except FireblocksRejected:
            return _fail_if_pending(withdrawal.pk, "Fireblocks refused the withdrawal.")
    provider_tx_id = str(response.get("id") or "")
    if not provider_tx_id:
        raise FireblocksUnavailable("Fireblocks did not return a transaction ID.")
    return _attach_provider_transaction(withdrawal.pk, provider_tx_id)


def _withdrawal_for(data):
    try:
        withdrawal_id = uuid.UUID(str(data.get("externalTxId")))
    except ValueError:
        withdrawal_id = None
    query = ChainWithdrawal.objects.select_for_update()
    item = query.filter(pk=withdrawal_id).first() if withdrawal_id else None
    return item or query.filter(provider_tx_id=str(data.get("id") or "")).first()


def _withdrawal_matches(withdrawal, data):
    source = data.get("source") or {}
    destination = str(data.get("destinationAddress") or "")
    return (
        data.get("assetId") == asset_id(withdrawal.network)
        and str(source.get("id")) == settings.FIREBLOCKS_TREASURY_VAULT_ID
        and _transaction_amount(data) == Decimal(withdrawal.amount_minor) / 100
        and (not destination or _same_address(withdrawal.network, destination, withdrawal.destination))
    )


def _apply_withdrawal(withdrawal, data):
    status = data.get("status")
    tx_hash = str(data.get("txHash") or "")
    if data.get("id") and not withdrawal.provider_tx_id:
        withdrawal.provider_tx_id = str(data["id"])
    open_statuses = (ChainWithdrawal.Status.PENDING, ChainWithdrawal.Status.SUBMITTED)
    if status == "COMPLETED":
        if withdrawal.status == ChainWithdrawal.Status.COMPLETED:
            return
        if withdrawal.status not in open_statuses:
            _flag_review(withdrawal, "Fireblocks completed a closed withdrawal.", tx_hash=tx_hash)
            return
        if not _withdrawal_matches(withdrawal, data):
            _flag_review(withdrawal, "Fireblocks transaction details do not match.", tx_hash=tx_hash)
            return
        wallet, clearing, fees = _lock_wallets(withdrawal.owner)
        withdrawal.ledger_transaction = _post(
            "CHAIN_WITHDRAWAL",
            f"chain-withdrawal:{withdrawal.pk}",
            [
                (wallet, LedgerEntry.Direction.DEBIT, withdrawal.total_minor),
                (clearing, LedgerEntry.Direction.CREDIT, withdrawal.amount_minor),
                (fees, LedgerEntry.Direction.CREDIT, withdrawal.fee_minor),
            ],
        )
        wallet.balance_minor -= withdrawal.total_minor
        wallet.reserved_minor -= withdrawal.total_minor
        clearing.balance_minor += withdrawal.amount_minor
        fees.balance_minor += withdrawal.fee_minor
        WalletAccount.objects.bulk_update((wallet, clearing, fees), ("balance_minor", "reserved_minor"))
        withdrawal.status = ChainWithdrawal.Status.COMPLETED
        withdrawal.tx_hash = tx_hash
        withdrawal.save()
        record_event(actor=None, action="custody.withdrawal_completed", obj=withdrawal, outcome="SUCCESS")
    elif status in FAILED_STATUSES:
        if withdrawal.status in open_statuses:
            _release_reservation(withdrawal, f"Fireblocks status: {status}.")
        elif withdrawal.status == ChainWithdrawal.Status.COMPLETED:
            _flag_review(withdrawal, f"Completed withdrawal later reported {status}.", tx_hash=tx_hash)


# Deposits


def _apply_deposit(data):
    status = data.get("status")
    provider_tx_id = str(data.get("id") or "")
    network = network_for_asset(data.get("assetId"))
    destination = data.get("destination") or {}
    source = data.get("source") or {}
    if not provider_tx_id or not network or destination.get("type") != "VAULT_ACCOUNT":
        return
    address = (
        DepositAddress.objects.select_related("owner")
        .filter(vault__vault_id=str(destination.get("id")), network=network)
        .first()
    )
    if address is None:
        return
    if source.get("type") not in EXTERNAL_SOURCE_TYPES:
        logger.warning("Ignored incoming custody transaction %s from an internal source", provider_tx_id)
        return
    existing = ChainDeposit.objects.select_for_update().filter(provider_tx_id=provider_tx_id).first()
    tx_hash = str(data.get("txHash") or "")
    if status in FAILED_STATUSES:
        if existing and existing.status == ChainDeposit.Status.CREDITED:
            _flag_review(existing, f"Credited deposit later reported {status}.", tx_hash=tx_hash)
        return
    if status != "COMPLETED" or existing:
        return
    amount = _transaction_amount(data)
    deposit = ChainDeposit(
        owner=address.owner,
        network=network,
        provider_tx_id=provider_tx_id,
        amount=amount or Decimal("0"),
        tx_hash=tx_hash,
    )
    if amount is None:
        deposit.status = ChainDeposit.Status.REVIEW
        deposit.failure_reason = "Fireblocks did not report a valid amount."
        deposit.save()
        logger.critical("Custody deposit %s needs review", provider_tx_id)
        return
    credit_minor = int((amount.quantize(CENT, rounding=ROUND_DOWN)) * 100)
    if credit_minor < settings.CUSTODY_MIN_DEPOSIT_MINOR:
        deposit.status = ChainDeposit.Status.BELOW_MINIMUM
        deposit.save()
        return
    wallet, clearing, _ = _lock_wallets(address.owner)
    if not wallet.is_active or wallet.balance_minor + credit_minor > MAX_BALANCE_MINOR:
        deposit.status = ChainDeposit.Status.REVIEW
        deposit.failure_reason = "The wallet cannot accept this deposit."
        deposit.save()
        logger.critical("Custody deposit %s needs review", provider_tx_id)
        return
    deposit.ledger_transaction = _post(
        "CHAIN_DEPOSIT",
        f"chain-deposit:{provider_tx_id}"[:120],
        [
            (clearing, LedgerEntry.Direction.DEBIT, credit_minor),
            (wallet, LedgerEntry.Direction.CREDIT, credit_minor),
        ],
    )
    clearing.balance_minor -= credit_minor
    wallet.balance_minor += credit_minor
    WalletAccount.objects.bulk_update((wallet, clearing), ("balance_minor",))
    deposit.credited_minor = credit_minor
    deposit.status = ChainDeposit.Status.CREDITED
    deposit.save()
    record_event(actor=None, action="custody.deposit_credited", obj=deposit, outcome="SUCCESS")


@transaction.atomic
def apply_transaction(data):
    """Apply Fireblocks transaction details. Safe to repeat and to receive out of order."""
    if data.get("status") not in FINAL_STATUSES:
        return
    withdrawal = _withdrawal_for(data)
    if withdrawal:
        _apply_withdrawal(withdrawal, data)
    else:
        _apply_deposit(data)


def sync_transaction(provider_tx_id):
    """Read the transaction from Fireblocks, so only its API can change balances."""
    apply_transaction(get_client().transaction(provider_tx_id))
