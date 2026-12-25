"""Task lifecycle: plan, run, approve, decline, cancel; preferences and shopping memory."""

import logging
from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from kombu.exceptions import OperationalError

from apps.audit.services import record_event
from apps.connectors.providers import ProviderError
from security.authorization import require_activity_access

from . import orchestrator
from .agents import execute_approved, usd
from .models import AgentPreference, ApprovalRequest, CommerceTask, Notification, ShoppingMemory, TaskLog, TaskStep
from .planner import PlanError, to_usd_minor, understand

logger = logging.getLogger(__name__)

MAX_ACTIVE_TASKS = 5
MAX_TASKS_PER_HOUR = 30
MAX_MEMORIES = 200


def get_preferences(user):
    preference, _ = AgentPreference.objects.get_or_create(owner=user)
    return preference


def remember(user, kind, summary, data=None):
    preference = get_preferences(user)
    if not preference.remember_history:
        return None
    memory = ShoppingMemory.objects.create(owner=user, kind=kind, summary=summary[:240], data=data or {})
    stale = ShoppingMemory.objects.filter(owner=user).order_by("-created_at", "-pk").values_list("pk", flat=True)[MAX_MEMORIES:]
    ShoppingMemory.objects.filter(pk__in=list(stale)).delete()
    return memory


def _dispatch(task_id):
    from .tasks import run_commerce_task

    try:
        run_commerce_task.apply_async(args=[str(task_id)], retry=False)
    except (OperationalError, OSError):
        logger.warning("Task queue unavailable; running the commerce task in the web process")
        orchestrator.run(task_id)


def queue_run(task):
    task_id = task.pk
    transaction.on_commit(lambda: _dispatch(task_id))


def _title(intent, text):
    base = intent.get("summary") or text
    return " ".join(base.split())[:160] or "Assistant task"


@transaction.atomic
def create_task(*, owner, text, conversation=None):
    require_activity_access(owner)
    text = " ".join((text or "").split())
    try:
        intent = understand(text)
    except PlanError as exc:
        raise ValidationError(str(exc)) from exc
    active = CommerceTask.objects.filter(owner=owner, status__in=CommerceTask.ACTIVE_STATUSES).count()
    if active >= MAX_ACTIVE_TASKS:
        raise ValidationError("You already have 5 tasks in progress. Finish or cancel one first.")
    if CommerceTask.objects.filter(owner=owner, created_at__gte=timezone.now() - timedelta(hours=1)).count() >= MAX_TASKS_PER_HOUR:
        raise ValidationError("Task limit reached. Please try again later.")
    intent_data = intent.as_dict()
    budget_usd_minor = to_usd_minor(intent.max_price)
    task = CommerceTask.objects.create(
        owner=owner, conversation=conversation, request=text[:2000], title=_title(intent_data, text), planner=intent.planner,
        plan={"intent": intent_data, "budget_usd_minor": budget_usd_minor},
    )
    steps = orchestrator.build_steps(task, intent_data)
    who = "AI planner" if intent.planner == "ai" else "Built-in planner"
    details = [f"category {intent.category}", f"looking for “{intent.query or 'anything'}”"]
    if intent.max_price:
        if budget_usd_minor is None:
            details.append(f"budget {intent.max_price['text']} (no exchange rate, so the budget can't be applied)")
        else:
            details.append(f"budget {intent.max_price['text']} ≈ {usd(budget_usd_minor)}")
            if intent.max_price.get("assumed_currency"):
                details.append("no currency given, so USD was assumed")
    orchestrator.log(task, f"{who} understood the request: {'; '.join(details)}.", agent="planner")
    for note in intent.notes:
        orchestrator.log(task, note, agent="planner", level=TaskLog.Level.WARNING)
    searches = sum(1 for s in steps if s.agent == "search" and s.input.get("source") == "connection")
    if intent.category not in ("email", "calendar") and searches == 0:
        orchestrator.log(task, "No connected platform can search this category yet. Connect one in Connections.", agent="planner", level=TaskLog.Level.WARNING)
    gated = [s.title for s in steps if s.requires_approval]
    orchestrator.log(
        task, f"Plan has {len(steps)} step{'s' if len(steps) != 1 else ''}."
        + (f" These wait for your approval: {', '.join(gated)}." if gated else " No step changes anything without you."),
        agent="planner",
    )
    if intent.max_price and budget_usd_minor is None:
        # Without a USD budget the agent must not prepare cart or order actions.
        TaskStep.objects.filter(task=task, requires_approval=True).update(status=TaskStep.Status.SKIPPED)
        orchestrator.log(task, "Cart and order steps were skipped because the budget currency couldn't be converted.", level=TaskLog.Level.WARNING)
    remember(owner, "SEARCHED", f"Asked: {text[:200]}", {"task_id": str(task.pk), "query": intent.query, "category": intent.category})
    record_event(actor=owner, action="agent.task_created", obj=task, outcome="PLANNED", metadata={"category": intent.category})
    if get_preferences(owner).auto_search:
        queue_run(task)
    else:
        orchestrator.log(task, "Waiting for you to start the run (automatic search is off in preferences).")
    return task


@transaction.atomic
def start_run(*, task, actor):
    locked = CommerceTask.objects.select_for_update().get(pk=task.pk)
    if locked.owner_id != actor.pk:
        raise PermissionDenied("Only the task owner can run it.")
    require_activity_access(actor)
    if locked.status != CommerceTask.Status.PLANNED:
        raise ValidationError("This task is not waiting to run.")
    queue_run(locked)
    return locked


@transaction.atomic
def cancel_task(*, task, actor):
    locked = CommerceTask.objects.select_for_update().get(pk=task.pk)
    if locked.owner_id != actor.pk:
        raise PermissionDenied("Only the task owner can cancel it.")
    if not locked.is_active:
        return locked
    locked.status = CommerceTask.Status.CANCELLED
    locked.completed_at = timezone.now()
    locked.save(update_fields=("status", "completed_at", "updated_at"))
    locked.approvals.filter(status=ApprovalRequest.Status.PENDING).update(status=ApprovalRequest.Status.REJECTED, decided_at=timezone.now())
    locked.steps.filter(status__in=(TaskStep.Status.PENDING, TaskStep.Status.AWAITING_APPROVAL)).update(status=TaskStep.Status.SKIPPED)
    orchestrator.log(locked, "Task cancelled by you. Nothing else will run.", level=TaskLog.Level.WARNING)
    record_event(actor=actor, action="agent.task_cancelled", obj=locked, outcome="CANCELLED")
    return locked


def _lock_pending(approval_id, actor):
    approval = ApprovalRequest.objects.select_for_update().select_related("task", "step").get(pk=approval_id)
    if approval.owner_id != actor.pk:
        raise PermissionDenied("Only the task owner can decide this.")
    if approval.status != ApprovalRequest.Status.PENDING:
        raise ValidationError("This request was already decided.")
    return approval


def approve(*, approval_id, actor, fingerprint):
    """Approve one exact snapshot and perform it. Never moves Finova wallet or Web3 funds."""
    require_activity_access(actor)
    with transaction.atomic():
        approval = _lock_pending(approval_id, actor)
        task = CommerceTask.objects.select_for_update().get(pk=approval.task_id)
        if task.status != CommerceTask.Status.AWAITING_APPROVAL:
            raise ValidationError("This task is no longer waiting for approval.")
        if approval.expires_at <= timezone.now():
            approval.status = ApprovalRequest.Status.EXPIRED
            approval.save(update_fields=("status",))
            TaskStep.objects.filter(pk=approval.step_id).update(status=TaskStep.Status.PENDING, started_at=None)
            task.status = CommerceTask.Status.PLANNED
            task.save(update_fields=("status", "updated_at"))
            orchestrator.log(task, "The approval request expired. Continue the task to get a fresh quote.", level=TaskLog.Level.WARNING)
            raise ValidationError("This request expired. Continue the task to get a fresh quote.")
        if not isinstance(fingerprint, str) or fingerprint != approval.fingerprint or orchestrator.fingerprint(approval.snapshot) != approval.fingerprint:
            raise ValidationError("The details changed. Review the request again.")
        approval.status = ApprovalRequest.Status.APPROVED
        approval.decided_at = timezone.now()
        approval.save(update_fields=("status", "decided_at"))
        orchestrator.log(task, f"You approved: {approval.get_action_display()}.", agent="orchestrator", step=approval.step)
        record_event(actor=actor, action="agent.approval_approved", obj=approval, outcome="APPROVED", metadata={"action": approval.action})
    step = approval.step
    try:
        result = execute_approved(approval)
    except (ProviderError, PermissionDenied, ValidationError) as exc:
        text = "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
        with transaction.atomic():
            ApprovalRequest.objects.filter(pk=approval.pk).update(status=ApprovalRequest.Status.FAILED, result={"error": text[:300]})
            TaskStep.objects.filter(pk=step.pk).update(status=TaskStep.Status.FAILED, finished_at=timezone.now(), output={"error": text[:300]})
            TaskStep.objects.filter(task=task, status=TaskStep.Status.PENDING).update(status=TaskStep.Status.SKIPPED)
            CommerceTask.objects.filter(pk=task.pk).update(status=CommerceTask.Status.FAILED, completed_at=timezone.now(), updated_at=timezone.now())
            orchestrator.log(task, text, agent=step.agent, step=step, level=TaskLog.Level.ERROR)
            orchestrator.notify(task, "Action not completed", text, level="ERROR")
        record_event(actor=actor, action="agent.approval_failed", obj=approval, outcome="FAILED", metadata={"action": approval.action})
        raise ValidationError(text) from exc
    with transaction.atomic():
        ApprovalRequest.objects.filter(pk=approval.pk).update(status=ApprovalRequest.Status.EXECUTED, result=result)
        step.status = TaskStep.Status.DONE
        step.output = result
        step.finished_at = timezone.now()
        step.connection_id = approval.connection_id
        step.save(update_fields=("status", "output", "finished_at", "connection"))
        snapshot = approval.snapshot
        if approval.action == ApprovalRequest.Action.CART_ADD:
            message = f"Added {snapshot['title']} to your {snapshot['source_name']} cart."
            remember(actor, "ADDED_TO_CART", f"Added {snapshot['title']} at {snapshot['source_name']}", {"sku": snapshot["sku"], "source": snapshot["source"], "price_usd_minor": snapshot["unit_price_usd_minor"]})
        elif approval.action == ApprovalRequest.Action.ORDER_PLACE:
            message = f"Order {result.get('confirmation', '')} placed at {snapshot['source_name']} for {usd(snapshot['total_usd_minor'])}" + (" (simulated, nothing charged)." if snapshot.get("simulated") else ".")
            remember(actor, "ORDERED", f"Ordered from {snapshot['source_name']} for {usd(snapshot['total_usd_minor'])}", {"confirmation": result.get("confirmation", "")})
        elif approval.action == ApprovalRequest.Action.BOOKING_HOLD:
            message = f"Hold {result.get('confirmation', '')} placed for {snapshot['title']}" + (" (simulated, nothing charged)." if snapshot.get("simulated") else ".")
            remember(actor, "ORDERED", f"Held {snapshot['title']}", {"confirmation": result.get("confirmation", "")})
        elif approval.action == ApprovalRequest.Action.PROPOSAL_CREATE:
            message = f"Prepared a Finova purchase proposal for {snapshot['title']}. Approve its exact terms on the proposal page."
        else:
            message = f"Added “{snapshot['summary']}” to your calendar."
        orchestrator.log(task, message, agent=step.agent, step=step, level=TaskLog.Level.SUCCESS)
        record_event(actor=actor, action="agent.approval_executed", obj=approval, outcome="EXECUTED", metadata={"action": approval.action})
        CommerceTask.objects.filter(pk=task.pk).update(status=CommerceTask.Status.RUNNING, updated_at=timezone.now())
        task.refresh_from_db()
        queue_run(task)
    return approval


@transaction.atomic
def reject(*, approval_id, actor):
    approval = _lock_pending(approval_id, actor)
    task = CommerceTask.objects.select_for_update().get(pk=approval.task_id)
    approval.status = ApprovalRequest.Status.REJECTED
    approval.decided_at = timezone.now()
    approval.save(update_fields=("status", "decided_at"))
    TaskStep.objects.filter(pk=approval.step_id).update(status=TaskStep.Status.REJECTED, finished_at=timezone.now())
    TaskStep.objects.filter(task=task, status=TaskStep.Status.PENDING).update(status=TaskStep.Status.SKIPPED)
    task.status = CommerceTask.Status.COMPLETED
    task.completed_at = timezone.now()
    task.save(update_fields=("status", "completed_at", "updated_at"))
    snapshot = approval.snapshot
    orchestrator.log(task, f"You declined: {approval.get_action_display()}. Nothing was changed and later steps were skipped.", step=approval.step, level=TaskLog.Level.WARNING)
    if snapshot.get("title"):
        remember(actor, "DECLINED", f"Declined {snapshot['title']} at {snapshot.get('source_name', '')}", {"sku": snapshot.get("sku", ""), "source": snapshot.get("source", "")})
    record_event(actor=actor, action="agent.approval_rejected", obj=approval, outcome="REJECTED", metadata={"action": approval.action})
    return approval


def mark_notifications_read(user, task=None):
    notifications = Notification.objects.filter(owner=user, read_at__isnull=True)
    if task is not None:
        notifications = notifications.filter(task=task)
    return notifications.update(read_at=timezone.now())
