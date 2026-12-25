import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.wallet.models import Currency, LedgerTransaction, WalletAccount


class AgentTask(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT"
        READY = "READY"
        RUNNING = "RUNNING"
        SUBMITTED = "SUBMITTED"
        VERIFIED = "VERIFIED"
        FAILED = "FAILED"
        COMPLETED = "COMPLETED"
        DISPUTED = "DISPUTED"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="owned_tasks", on_delete=models.PROTECT)
    worker = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="assigned_tasks", on_delete=models.PROTECT)
    title = models.CharField(max_length=160)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    deadline = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)


class TaskPolicyVersion(models.Model):
    task = models.ForeignKey(AgentTask, related_name="policies", on_delete=models.PROTECT)
    version = models.PositiveIntegerField()
    max_spend_minor = models.BigIntegerField(validators=[MinValueValidator(0)])
    currency = models.CharField(max_length=4, choices=Currency.choices)
    allowed_tools = models.JSONField(default=list)
    allowed_actions = models.JSONField(default=list)
    allowed_recipient_ids = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("task", "version"), name="task_policy_version_unique"),
            models.UniqueConstraint(fields=("task",), condition=models.Q(is_active=True), name="task_one_active_policy"),
            models.CheckConstraint(condition=models.Q(max_spend_minor__gte=0), name="policy_budget_nonnegative"),
        ]


class ActionIntent(models.Model):
    class Status(models.TextChoices):
        PROPOSED = "PROPOSED"
        ALLOWED = "ALLOWED"
        DENIED = "DENIED"
        CONSUMED = "CONSUMED"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    task = models.ForeignKey(AgentTask, related_name="intents", on_delete=models.PROTECT)
    policy = models.ForeignKey(TaskPolicyVersion, on_delete=models.PROTECT)
    action_type = models.CharField(max_length=60)
    tool = models.CharField(max_length=80)
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    amount_minor = models.BigIntegerField(default=0, validators=[MinValueValidator(0)])
    currency = models.CharField(max_length=4, choices=Currency.choices)
    parameters = models.JSONField(default=dict)
    idempotency_key = models.CharField(max_length=120, unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PROPOSED)
    reason_code = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class BudgetReservation(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE"
        CONSUMED = "CONSUMED"
        RELEASED = "RELEASED"

    intent = models.OneToOneField(ActionIntent, on_delete=models.PROTECT)
    task = models.ForeignKey(AgentTask, related_name="reservations", on_delete=models.PROTECT)
    amount_minor = models.BigIntegerField(validators=[MinValueValidator(0)])
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(amount_minor__gte=0), name="reservation_amount_nonnegative")]


class VerificationRun(models.Model):
    class Verdict(models.TextChoices):
        PASS = "PASS"  # nosec B105
        FAIL = "FAIL"
        INCONCLUSIVE = "INCONCLUSIVE"

    task = models.ForeignKey(AgentTask, related_name="verification_runs", on_delete=models.PROTECT)
    verdict = models.CharField(max_length=20, choices=Verdict.choices)
    required_checks_passed = models.BooleanField(default=False)
    evidence = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)


class AcceptanceCriterion(models.Model):
    task = models.ForeignKey(AgentTask, related_name="criteria", on_delete=models.PROTECT)
    policy = models.ForeignKey(TaskPolicyVersion, related_name="criteria", on_delete=models.PROTECT)
    description = models.CharField(max_length=240)
    required = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)


class TaskArtifact(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    task = models.ForeignKey(AgentTask, related_name="artifacts", on_delete=models.PROTECT)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    text = models.TextField(blank=True)
    file = models.FileField(upload_to="task-artifacts/%Y/%m/", blank=True)
    original_name = models.CharField(max_length=180, blank=True)
    sha256 = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)


class ConditionalPayment(models.Model):
    class Status(models.TextChoices):
        FUNDED = "FUNDED"
        RELEASED = "RELEASED"
        REFUNDED = "REFUNDED"
        DISPUTED = "DISPUTED"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    task = models.OneToOneField(AgentTask, related_name="payment", on_delete=models.PROTECT)
    payer_account = models.ForeignKey(WalletAccount, related_name="funded_payments", on_delete=models.PROTECT)
    payee_account = models.ForeignKey(WalletAccount, related_name="received_payments", on_delete=models.PROTECT)
    amount_minor = models.BigIntegerField(validators=[MinValueValidator(1)])
    currency = models.CharField(max_length=4, choices=Currency.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.FUNDED)
    idempotency_key = models.CharField(max_length=120, unique=True)
    settlement_transaction = models.OneToOneField(LedgerTransaction, null=True, blank=True, on_delete=models.PROTECT)
    dispute_opened_at = models.DateTimeField(null=True, blank=True)
    dispute_reason = models.CharField(max_length=240, blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    resolution_reason = models.CharField(max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        permissions = [("resolve_dispute", "Can resolve disputes")]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount_minor__gt=0), name="payment_amount_positive"),
            models.CheckConstraint(condition=~models.Q(payer_account=models.F("payee_account")), name="payment_wallets_differ"),
            models.CheckConstraint(condition=models.Q(currency__in=Currency.values), name="payment_currency_valid"),
        ]

