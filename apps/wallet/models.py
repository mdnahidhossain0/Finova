import uuid
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Currency(models.TextChoices):
    """Ledger currencies. USDT is the only active wallet asset; the rest are read-only history."""

    USDT = "USDT", "USDT"
    USD = "USD", "USD ($)"
    BDT = "BDT", "BDT (৳)"
    CNY = "CNY", "CNY (¥)"


class PriceCurrency(models.TextChoices):
    """Currency for catalog prices and budget estimates: USD only.

    Local currencies appear only as display estimates (apps/fx). Older BDT/CNY prices were
    converted to USD by migration shopping 0003 / budgets 0003.
    """

    USD = "USD", "USD ($)"


class WalletAccount(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    currency = models.CharField(max_length=4, choices=Currency.choices)
    balance_minor = models.BigIntegerField(default=0, validators=[MinValueValidator(0)])
    reserved_minor = models.BigIntegerField(default=0, validators=[MinValueValidator(0)])
    is_active = models.BooleanField(default=True)
    # System wallets offset on-chain movements, so custody clearing can go negative.
    is_system = models.BooleanField(default=False, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("owner", "currency"), name="wallet_owner_currency_unique"),
            models.CheckConstraint(condition=models.Q(balance_minor__gte=0) | models.Q(is_system=True), name="wallet_balance_nonnegative"),
            models.CheckConstraint(condition=models.Q(reserved_minor__gte=0), name="wallet_reserved_nonnegative"),
            models.CheckConstraint(condition=models.Q(balance_minor__gte=models.F("reserved_minor")) | models.Q(is_system=True), name="wallet_reserve_within_balance"),
            models.CheckConstraint(condition=models.Q(currency__in=Currency.values), name="wallet_currency_valid"),
        ]


class LedgerTransaction(models.Model):
    class Status(models.TextChoices):
        POSTED = "POSTED"
        REVERSED = "REVERSED"
        RECONCILIATION_REQUIRED = "RECONCILIATION_REQUIRED"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transaction_type = models.CharField(max_length=30)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.POSTED)
    idempotency_key = models.CharField(max_length=120, unique=True)
    reference = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    posted_at = models.DateTimeField(auto_now_add=True)
    sealed = models.BooleanField(default=False, editable=False)


class LedgerEntry(models.Model):
    class Direction(models.TextChoices):
        DEBIT = "DEBIT"
        CREDIT = "CREDIT"

    transaction = models.ForeignKey(LedgerTransaction, related_name="entries", on_delete=models.PROTECT)
    account = models.ForeignKey(WalletAccount, related_name="entries", on_delete=models.PROTECT)
    direction = models.CharField(max_length=6, choices=Direction.choices)
    amount_minor = models.BigIntegerField(validators=[MinValueValidator(1)])
    currency = models.CharField(max_length=4, choices=Currency.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(amount_minor__gt=0), name="entry_amount_positive"),
            models.CheckConstraint(condition=models.Q(currency__in=Currency.values), name="entry_currency_valid"),
            models.CheckConstraint(condition=models.Q(direction__in=("DEBIT", "CREDIT")), name="entry_direction_valid"),
        ]
        indexes = [models.Index(fields=("account", "-created_at"), name="entry_account_created_idx")]


class Transfer(models.Model):
    class Status(models.TextChoices):
        POSTED = "POSTED"
        REJECTED = "REJECTED"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="sent_transfers", on_delete=models.PROTECT)
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="received_transfers", on_delete=models.PROTECT)
    amount_minor = models.BigIntegerField(validators=[MinValueValidator(1)])
    currency = models.CharField(max_length=4, choices=Currency.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.POSTED)
    idempotency_key = models.CharField(max_length=120, unique=True)
    ledger_transaction = models.OneToOneField(LedgerTransaction, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(amount_minor__gt=0), name="transfer_amount_positive"),
            models.CheckConstraint(condition=~models.Q(sender=models.F("recipient")), name="transfer_parties_differ"),
            models.CheckConstraint(condition=models.Q(currency__in=Currency.values), name="transfer_currency_valid"),
            models.CheckConstraint(condition=models.Q(status__in=("POSTED", "REJECTED")), name="transfer_status_valid"),
        ]
        indexes = [
            models.Index(fields=("sender", "-created_at"), name="transfer_sender_created_idx"),
            models.Index(fields=("recipient", "-created_at"), name="transfer_recipient_created_idx"),
        ]


class ChainNetwork(models.TextChoices):
    TON = "TON", "TON"
    POLYGON = "POLYGON", "Polygon"


class CustodyVault(models.Model):
    owner = models.OneToOneField(settings.AUTH_USER_MODEL, related_name="custody_vault", on_delete=models.PROTECT)
    vault_id = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)


class DepositAddress(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="deposit_addresses", on_delete=models.PROTECT)
    vault = models.ForeignKey(CustodyVault, related_name="addresses", on_delete=models.PROTECT)
    network = models.CharField(max_length=8, choices=ChainNetwork.choices)
    address = models.CharField(max_length=128)
    tag = models.CharField(max_length=128, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("owner", "network"), name="deposit_owner_network_unique"),
            models.UniqueConstraint(fields=("vault", "network"), name="deposit_vault_network_unique"),
        ]


class ChainDeposit(models.Model):
    class Status(models.TextChoices):
        CREDITED = "CREDITED", "Credited"
        BELOW_MINIMUM = "BELOW_MINIMUM", "Below minimum"
        REVIEW = "REVIEW", "Under review"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="chain_deposits", on_delete=models.PROTECT)
    network = models.CharField(max_length=8, choices=ChainNetwork.choices)
    provider_tx_id = models.CharField(max_length=64, unique=True)
    amount = models.DecimalField(max_digits=30, decimal_places=6)
    credited_minor = models.BigIntegerField(default=0, validators=[MinValueValidator(0)])
    status = models.CharField(max_length=16, choices=Status.choices)
    tx_hash = models.CharField(max_length=128, blank=True)
    failure_reason = models.CharField(max_length=160, blank=True)
    ledger_transaction = models.OneToOneField(LedgerTransaction, null=True, blank=True, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=("owner", "-created_at"), name="deposit_owner_created_idx")]


class ChainWithdrawal(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Waiting to send"
        SUBMITTED = "SUBMITTED", "Sending"
        COMPLETED = "COMPLETED", "Completed"
        FAILED = "FAILED", "Failed, funds returned"
        REVIEW = "REVIEW", "Under review"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="chain_withdrawals", on_delete=models.PROTECT)
    network = models.CharField(max_length=8, choices=ChainNetwork.choices)
    destination = models.CharField(max_length=128)
    amount_minor = models.BigIntegerField(validators=[MinValueValidator(1)])
    fee_minor = models.BigIntegerField(default=0, validators=[MinValueValidator(0)])
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    idempotency_key = models.CharField(max_length=80, unique=True)
    provider_tx_id = models.CharField(max_length=64, null=True, blank=True, unique=True)
    tx_hash = models.CharField(max_length=128, blank=True)
    failure_reason = models.CharField(max_length=160, blank=True)
    ledger_transaction = models.OneToOneField(LedgerTransaction, null=True, blank=True, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(amount_minor__gt=0), name="withdrawal_amount_positive"),
            models.CheckConstraint(condition=models.Q(fee_minor__gte=0), name="withdrawal_fee_nonnegative"),
        ]
        indexes = [
            models.Index(fields=("owner", "-created_at"), name="withdrawal_owner_created_idx"),
            models.Index(fields=("status", "updated_at"), name="withdrawal_status_updated_idx"),
        ]

    @property
    def total_minor(self):
        return self.amount_minor + self.fee_minor


class RiskAddress(models.Model):
    class Network(models.TextChoices):
        TON = "TON", "TON"
        POLYGON = "POLYGON", "Polygon"
        TRON = "TRON", "TRON"

    class RiskLevel(models.TextChoices):
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"

    network = models.CharField(max_length=8, choices=Network.choices)
    address = models.CharField(max_length=128)
    risk_level = models.CharField(max_length=10, choices=RiskLevel.choices, default=RiskLevel.HIGH)
    reason = models.CharField(max_length=240)
    source = models.CharField(max_length=160, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("network", "address")
        constraints = [models.UniqueConstraint(fields=("network", "address"), name="risk_address_network_unique")]

    def __str__(self):
        return f"{self.network} · {self.address[:10]}… · {self.risk_level}"


class RiskAssessment(models.Model):
    class Status(models.TextChoices):
        PASS = "PASS", "Local checks passed"
        REVIEW = "REVIEW", "Manual review"
        BLOCKED = "BLOCKED", "Blocked"

    class Purpose(models.TextChoices):
        PERSONAL_TRANSFER = "PERSONAL_TRANSFER", "Personal transfer"
        PURCHASE = "PURCHASE", "Purchase"
        BUSINESS_PAYMENT = "BUSINESS_PAYMENT", "Business payment"
        WALLET_MOVE = "WALLET_MOVE", "Move between my wallets"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="risk_assessments", on_delete=models.PROTECT)
    network = models.CharField(max_length=8, choices=RiskAddress.Network.choices)
    destination_fingerprint = models.CharField(max_length=64)
    destination_hint = models.CharField(max_length=24)
    amount = models.DecimalField(max_digits=18, decimal_places=6, validators=[MinValueValidator(Decimal("0.000001"))])
    purpose = models.CharField(max_length=24, choices=Purpose.choices, default=Purpose.PERSONAL_TRANSFER)
    status = models.CharField(max_length=10, choices=Status.choices)
    findings = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=("owner", "-created_at"), name="risk_owner_created_idx")]

