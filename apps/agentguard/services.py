from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.audit.services import record_event
from apps.wallet.models import LedgerEntry, LedgerTransaction, WalletAccount
from apps.wallet.services import SUPPORTED_CURRENCIES, USDT_ONLY_MESSAGE, transfer_limit_status
from security.authorization import has_explicit_permission, require_activity_access

from .models import ActionIntent, AgentTask, BudgetReservation, ConditionalPayment, VerificationRun


@transaction.atomic
def authorize_intent(*, task, policy, action_type, tool, recipient, amount_minor, currency, parameters, idempotency_key):
    require_activity_access(task.owner, verified_email=True)
    policy = type(policy).objects.select_for_update().get(pk=policy.pk)
    existing = ActionIntent.objects.filter(idempotency_key=idempotency_key).first()
    if existing:
        if (
            existing.task_id != task.pk or existing.policy_id != policy.pk
            or existing.action_type != action_type or existing.tool != tool
            or existing.recipient_id != (recipient.pk if recipient else None)
            or existing.amount_minor != amount_minor or existing.currency != currency
            or existing.parameters != parameters
        ):
            raise ValidationError("Idempotency key was already used for another action.")
        return existing
    if policy.task_id != task.id or not policy.is_active:
        raise PermissionDenied("The task policy is not active.")
    if action_type not in policy.allowed_actions or tool not in policy.allowed_tools:
        raise PermissionDenied("The proposed action is outside task policy.")
    if recipient and str(recipient.id) not in policy.allowed_recipient_ids:
        raise PermissionDenied("The recipient is outside task policy.")
    if currency != policy.currency or type(amount_minor) is not int or amount_minor < 0:
        raise ValidationError("Invalid amount or currency.")

    type(policy).objects.select_for_update().get(pk=policy.pk)
    reserved = task.reservations.exclude(status=BudgetReservation.Status.RELEASED).aggregate(
        total=Sum("amount_minor")
    )["total"] or 0
    if reserved + amount_minor > policy.max_spend_minor:
        raise PermissionDenied("Task budget exceeded.")

    intent = ActionIntent.objects.create(
        task=task,
        policy=policy,
        action_type=action_type,
        tool=tool,
        recipient=recipient,
        amount_minor=amount_minor,
        currency=currency,
        parameters=parameters,
        idempotency_key=idempotency_key,
        status=ActionIntent.Status.ALLOWED,
        reason_code="POLICY_PASS",
    )
    BudgetReservation.objects.create(task=task, intent=intent, amount_minor=amount_minor)
    record_event(actor=task.owner, action="agentguard.intent_allowed", obj=intent, outcome="SUCCESS")
    return intent


@transaction.atomic
def fund_payment(*, task, amount_minor, currency, idempotency_key):
    task = AgentTask.objects.select_for_update().get(pk=task.pk)
    require_activity_access(task.owner, verified_email=True)
    require_activity_access(task.worker, verified_email=True)
    existing = ConditionalPayment.objects.filter(task=task).first()
    if existing:
        if existing.amount_minor != amount_minor or existing.currency != currency or existing.idempotency_key != idempotency_key:
            raise ValidationError("This task is already funded with different terms.")
        return existing
    if currency not in SUPPORTED_CURRENCIES:
        raise ValidationError(USDT_ONLY_MESSAGE)
    if type(amount_minor) is not int or amount_minor <= 0 or task.owner_id == task.worker_id:
        raise ValidationError("Amount must be positive.")
    if task.deadline <= timezone.now():
        raise ValidationError("This task has expired and cannot be funded.")
    policy = task.policies.filter(is_active=True, currency=currency).first()
    if not policy or amount_minor > policy.max_spend_minor:
        raise PermissionDenied("Funding must remain within the active task policy.")
    accounts = {
        account.owner_id: account
        for account in WalletAccount.objects.select_for_update().filter(
            owner_id__in=(task.owner_id, task.worker_id), currency=currency,
        ).order_by("pk")
    }
    payer = accounts.get(task.owner_id)
    payee = accounts.get(task.worker_id)
    if not payer or not payee or not payer.is_active or not payee.is_active:
        raise ValidationError("Both wallets must be active.")
    # The payer wallet lock serializes this check with transfers and withdrawals.
    remaining = transfer_limit_status(task.owner)[currency]["remaining_minor"]
    if remaining is not None and amount_minor > remaining:
        raise ValidationError("Daily transfer limit exceeded.")
    if payer.balance_minor - payer.reserved_minor < amount_minor:
        raise ValidationError("Insufficient available funds.")
    payer.reserved_minor += amount_minor
    payer.save(update_fields=["reserved_minor"])
    return ConditionalPayment.objects.create(
        task=task,
        payer_account=payer,
        payee_account=payee,
        amount_minor=amount_minor,
        currency=currency,
        idempotency_key=idempotency_key,
    )


@transaction.atomic
def release_payment(*, payment, actor, idempotency_key):
    require_activity_access(actor, verified_email=True)
    payment = ConditionalPayment.objects.select_for_update().select_related("task").get(pk=payment.pk)
    if actor != payment.task.owner:
        raise PermissionDenied("Only the task owner can approve release.")
    require_activity_access(payment.task.worker, verified_email=True)
    if payment.status == ConditionalPayment.Status.RELEASED:
        return payment
    if payment.status != ConditionalPayment.Status.FUNDED:
        raise ValidationError("Payment is not eligible for release.")
    if actor != payment.task.owner:
        raise PermissionDenied("Only the task owner can approve release.")
    verification = payment.task.verification_runs.order_by("-created_at").first()
    if not verification or verification.verdict != VerificationRun.Verdict.PASS or not verification.required_checks_passed:
        raise PermissionDenied("Required verification has not passed.")

    accounts = {
        account.pk: account
        for account in WalletAccount.objects.select_for_update().filter(
            pk__in=(payment.payer_account_id, payment.payee_account_id)
        ).order_by("pk")
    }
    payer = accounts[payment.payer_account_id]
    payee = accounts[payment.payee_account_id]
    if not payer.is_active or not payee.is_active:
        raise PermissionDenied("Both wallets must be active.")
    ledger = LedgerTransaction.objects.create(
        transaction_type="CONDITIONAL_RELEASE",
        idempotency_key=f"conditional:{payment.pk}:{idempotency_key}",
    )
    LedgerEntry.objects.bulk_create(
        [
            LedgerEntry(transaction=ledger, account=payer, direction="DEBIT", amount_minor=payment.amount_minor, currency=payment.currency),
            LedgerEntry(transaction=ledger, account=payee, direction="CREDIT", amount_minor=payment.amount_minor, currency=payment.currency),
        ]
    )
    payer.balance_minor -= payment.amount_minor
    payer.reserved_minor -= payment.amount_minor
    payee.balance_minor += payment.amount_minor
    WalletAccount.objects.bulk_update((payer, payee), ("balance_minor", "reserved_minor"))
    payment.status = ConditionalPayment.Status.RELEASED
    payment.settlement_transaction = ledger
    payment.save(update_fields=("status", "settlement_transaction"))
    record_event(actor=actor, action="conditional_payment.released", obj=payment, outcome="SUCCESS")
    return payment


@transaction.atomic
def open_dispute(*, payment, actor, reason):
    require_activity_access(actor)
    payment = ConditionalPayment.objects.select_for_update().select_related("task").get(pk=payment.pk)
    if actor not in (payment.task.owner, payment.task.worker):
        raise PermissionDenied("Only a payment party can open a dispute.")
    if payment.status != ConditionalPayment.Status.FUNDED:
        raise ValidationError("Payment is not eligible for dispute.")
    payment.status = ConditionalPayment.Status.DISPUTED
    payment.dispute_opened_at = timezone.now()
    payment.dispute_reason = reason[:240]
    payment.save(update_fields=("status", "dispute_opened_at", "dispute_reason"))
    return payment


@transaction.atomic
def resolve_dispute(*, payment, operator, outcome, reason):
    require_activity_access(operator)
    payment = ConditionalPayment.objects.select_for_update().select_related("task").get(pk=payment.pk)
    if not has_explicit_permission(operator, "agentguard.resolve_dispute"):
        raise PermissionDenied("Dispute resolution permission is required.")
    if operator.pk in (payment.task.owner_id, payment.task.worker_id):
        raise PermissionDenied("An operator cannot resolve a dispute they are a party to.")
    if payment.status != ConditionalPayment.Status.DISPUTED:
        raise ValidationError("Payment is not disputed.")
    if outcome not in (ConditionalPayment.Status.RELEASED, ConditionalPayment.Status.REFUNDED):
        raise ValidationError("Dispute outcome must be full release or full refund.")
    accounts = list(WalletAccount.objects.select_for_update().filter(
        pk__in=(payment.payer_account_id, payment.payee_account_id),
    ).order_by("pk"))
    payer = next(account for account in accounts if account.pk == payment.payer_account_id)
    if outcome == ConditionalPayment.Status.REFUNDED:
        payer.reserved_minor -= payment.amount_minor
        payer.save(update_fields=["reserved_minor"])
        payment.status = outcome
        payment.resolved_by = operator
        payment.resolution_reason = reason[:240]
        payment.save(update_fields=("status", "resolved_by", "resolution_reason"))
        return payment
    payment.status = ConditionalPayment.Status.FUNDED
    payment.save(update_fields=["status"])
    VerificationRun.objects.get_or_create(
        task=payment.task,
        verdict=VerificationRun.Verdict.PASS,
        required_checks_passed=True,
        defaults={"evidence": {"operator_resolution": True}},
    )
    released = release_payment(payment=payment, actor=payment.task.owner, idempotency_key=f"dispute:{payment.pk}")
    released.resolved_by = operator
    released.resolution_reason = reason[:240]
    released.save(update_fields=("resolved_by", "resolution_reason"))
    return released



# Task lifecycle shared by the web views and the mobile API.


def _split_list(value):
    return [item.strip() for item in value.split(",") if item.strip()]


@transaction.atomic
def create_task(*, owner, worker, title, deadline, budget_minor, currency, allowed_tools, allowed_actions, criteria):
    """Create a READY task with its first policy version and acceptance criteria."""
    from apps.wallet.services import ensure_wallets

    from .models import AcceptanceCriterion, TaskPolicyVersion

    if not owner.is_verified:
        raise ValidationError("Verify your email before creating tasks.")
    if worker == owner:
        raise ValidationError("Task owner and worker must differ.")
    ensure_wallets(owner)
    ensure_wallets(worker)
    task = AgentTask.objects.create(owner=owner, worker=worker, title=title, deadline=deadline, status=AgentTask.Status.READY)
    policy = TaskPolicyVersion.objects.create(
        task=task,
        version=1,
        max_spend_minor=budget_minor,
        currency=currency,
        allowed_tools=_split_list(allowed_tools),
        allowed_actions=_split_list(allowed_actions),
        allowed_recipient_ids=[str(worker.pk)],
    )
    AcceptanceCriterion.objects.bulk_create([AcceptanceCriterion(task=task, policy=policy, description=value) for value in criteria])
    return task


@transaction.atomic
def submit_artifact(*, task, actor, text="", upload=None):
    """Record the worker's deliverable (text and/or an already-validated file) for verification."""
    import hashlib

    from .models import TaskArtifact

    if actor != task.worker:
        raise PermissionDenied("Only the assigned worker can submit an artifact.")
    if not text and not upload:
        raise ValidationError("Submit text or an approved file.")
    content = upload.read() if upload else text.encode()
    if upload:
        upload.seek(0)
    artifact = TaskArtifact.objects.create(
        task=task,
        submitted_by=actor,
        text=text,
        file=upload or "",
        original_name=upload.name if upload else "",
        sha256=hashlib.sha256(content).hexdigest(),
    )
    task.status = AgentTask.Status.SUBMITTED
    task.save(update_fields=["status"])
    return artifact


@transaction.atomic
def record_verification(*, task, actor, verdict, notes):
    if actor != task.owner:
        raise PermissionDenied("Only the task owner can record verification.")
    if verdict not in VerificationRun.Verdict.values:
        raise ValidationError("Choose pass, fail or inconclusive.")
    if not task.artifacts.exists():
        raise ValidationError("A submitted artifact and complete verification result are required.")
    passed = verdict == VerificationRun.Verdict.PASS
    run = VerificationRun.objects.create(
        task=task,
        verdict=verdict,
        required_checks_passed=passed,
        evidence={"notes": notes, "criteria": list(task.criteria.values_list("description", flat=True))},
    )
    task.status = AgentTask.Status.VERIFIED if passed else AgentTask.Status.FAILED
    task.save(update_fields=["status"])
    return run


def fund_task(*, task, actor, amount_minor):
    """Reserve the owner's funds for the task, within the active policy budget."""
    if actor != task.owner:
        raise PermissionDenied("Only the task owner can fund the hold.")
    policy = task.policies.get(is_active=True)
    if amount_minor > policy.max_spend_minor:
        raise ValidationError("Payment cannot exceed the task budget.")
    return fund_payment(task=task, amount_minor=amount_minor, currency=policy.currency, idempotency_key=f"task:{task.pk}")


@transaction.atomic
def release_task(*, task, actor):
    payment = ConditionalPayment.objects.filter(task=task).first()
    if payment is None:
        raise ValidationError("This task has no funded payment.")
    released = release_payment(payment=payment, actor=actor, idempotency_key=f"owner:{task.pk}")
    task.status = AgentTask.Status.COMPLETED
    task.save(update_fields=["status"])
    return released


@transaction.atomic
def dispute_task(*, task, actor, reason):
    payment = ConditionalPayment.objects.filter(task=task).first()
    if payment is None:
        raise ValidationError("This task has no funded payment.")
    disputed = open_dispute(payment=payment, actor=actor, reason=reason)
    task.status = AgentTask.Status.DISPUTED
    task.save(update_fields=["status"])
    return disputed
