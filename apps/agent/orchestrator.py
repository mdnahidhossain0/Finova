"""Builds the step graph for a plan and runs it, one specialist agent per step.

Each step is claimed atomically, its outcome and log lines are committed as soon as it ends (so
the progress page sees them), and the run stops at the first step that needs the owner's
approval. Approving resumes the run from the next pending step.
"""

import hashlib
import json
import logging
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.connectors.models import Connection
from apps.connectors.providers import ProviderError
from apps.connectors.providers.base import SEARCH_CAPABILITY
from apps.connectors.services import active_connections
from security.authorization import require_activity_access

from .agents import AGENTS, FINOVA_CATALOG, StepResult, usd
from .models import ApprovalRequest, CommerceTask, Notification, TaskLog, TaskStep

logger = logging.getLogger(__name__)


def fingerprint(snapshot):
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


def log(task, message, *, agent="orchestrator", level=TaskLog.Level.INFO, step=None):
    return TaskLog.objects.create(task=task, step=step, agent=agent, level=level, message=message[:500])


def notify(task, title, body="", level="INFO"):
    return Notification.objects.create(owner=task.owner, task=task, title=title[:160], body=body[:500], level=level)


def build_steps(task, intent):
    """Create the steps for this plan. Search fans out to one agent per eligible connection."""
    category = intent["category"]
    steps = []

    def add(agent, title, *, connection=None, requires_approval=False, **data):
        steps.append(TaskStep(
            task=task, position=len(steps) + 1, agent=agent, title=title[:160], connection=connection,
            requires_approval=requires_approval, input=data,
        ))

    if category == "email":
        for connection in active_connections(task.owner, "email.read")[:1]:
            add("email", f"Search {connection.spec.name} email", connection=connection)
        if not steps:
            add("email", "Search email (connect Google first)")
    elif category == "calendar":
        connection = next(iter(active_connections(task.owner, "calendar.read")), None)
        if intent.get("wants_event"):
            connection = next(iter(active_connections(task.owner, "calendar.write")), connection)
            add("calendar_create", "Create the calendar event", connection=connection, requires_approval=True)
        else:
            add("calendar", "Read upcoming calendar events", connection=connection)
    else:
        capability = SEARCH_CAPABILITY.get(category, "catalog.search")
        for connection in active_connections(task.owner, capability):
            if category in connection.spec.search_categories:
                add("search", f"Search {connection.spec.name}", connection=connection, source="connection")
        if category in ("electronics", "general"):
            add("search", "Search the Finova catalog", source=FINOVA_CATALOG)
        add("compare", "Compare options and pick the best")
        if category in ("travel", "hotel"):
            if intent.get("wants_booking"):
                add("booking", "Hold the best booking", requires_approval=True)
        else:
            if intent.get("wants_cart") or intent.get("wants_checkout"):
                add("cart", "Add the best option to your cart", requires_approval=True)
            if intent.get("wants_checkout"):
                add("checkout", "Place the order", requires_approval=True)
    TaskStep.objects.bulk_create(steps)
    return steps


def _context(task):
    from .services import get_preferences

    steps = list(task.steps.order_by("position"))
    connections = list(Connection.objects.filter(owner=task.owner, status=Connection.Status.ACTIVE))
    return {
        "intent": task.plan.get("intent", {}),
        "budget_usd_minor": task.plan.get("budget_usd_minor"),
        "preference": get_preferences(task.owner),
        "steps": steps,
        "connections": connections,
        "has_connections": bool(connections),
    }


def _finish(task):
    steps = list(task.steps.all())
    best = next((s.output.get("best") for s in reversed(steps) if s.agent == "compare" and s.output.get("best")), None)
    done = [s for s in steps if s.requires_approval and s.status == TaskStep.Status.DONE]
    task.result = {"best": best, "executed": [s.output for s in done]}
    task.status = CommerceTask.Status.COMPLETED
    task.completed_at = timezone.now()
    task.save(update_fields=("result", "status", "completed_at", "updated_at"))
    if best and not done:
        summary = f"Best option: {best['title']} at {best['source_name']} for {usd(best['price_usd_minor'])}."
    elif done:
        summary = "Approved actions were completed."
    else:
        summary = "No matching options were found."
    log(task, f"Task finished. {summary}", level=TaskLog.Level.SUCCESS)
    notify(task, "Task finished", f"{task.title}: {summary}", level="SUCCESS")
    from .services import remember

    if best:
        remember(task.owner, "CHOSEN", f"{best['title']} at {best['source_name']} for {usd(best['price_usd_minor'])}", {
            "task_id": str(task.pk), "sku": best["sku"], "source": best["source"], "price_usd_minor": best["price_usd_minor"],
        })


def _request_approval(task, step, result):
    approval = result.approval
    snapshot = {"action": approval["action"], **approval["snapshot"]}
    ApprovalRequest.objects.create(
        task=task, step=step, owner=task.owner, action=approval["action"], connection=approval["connection"],
        snapshot=snapshot, fingerprint=fingerprint(snapshot),
        expires_at=timezone.now() + timedelta(minutes=settings.AGENT_APPROVAL_TTL_MINUTES),
    )
    step.status = TaskStep.Status.AWAITING_APPROVAL
    step.save(update_fields=("status",))
    CommerceTask.objects.filter(pk=task.pk).update(status=CommerceTask.Status.AWAITING_APPROVAL, updated_at=timezone.now())
    notify(task, "Approval needed", result.message, level="WARNING")


def run(task_id):
    with transaction.atomic():
        task = CommerceTask.objects.select_for_update().select_related("owner").filter(pk=task_id).first()
        if task is None or task.status not in (CommerceTask.Status.PLANNED, CommerceTask.Status.RUNNING):
            return
        try:
            require_activity_access(task.owner)
        except PermissionDenied as exc:
            task.status = CommerceTask.Status.FAILED
            task.save(update_fields=("status", "updated_at"))
            log(task, str(exc), level=TaskLog.Level.ERROR)
            return
        if task.status == CommerceTask.Status.PLANNED:
            task.status = CommerceTask.Status.RUNNING
            task.save(update_fields=("status", "updated_at"))
            log(task, "Started running the plan.")
    while True:
        step = task.steps.filter(status=TaskStep.Status.PENDING).order_by("position").first()
        if step is None:
            break
        if CommerceTask.objects.filter(pk=task.pk, status=CommerceTask.Status.RUNNING).count() == 0:
            return  # cancelled, or another run is waiting on approval
        if TaskStep.objects.filter(pk=step.pk, status=TaskStep.Status.PENDING).update(
            status=TaskStep.Status.RUNNING, started_at=timezone.now(),
        ) != 1:
            continue
        step.refresh_from_db()
        log(task, f"Started: {step.title}…", agent=step.agent, step=step)
        try:
            result = AGENTS[step.agent](task, step, _context(task))
        except (ProviderError, PermissionDenied, ValidationError) as exc:
            text = "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            result = StepResult("FAILED", text or "The step could not be completed.", level=TaskLog.Level.ERROR)
        except Exception:  # noqa: BLE001 - one broken step must not leave the task running
            logger.exception("Commerce agent step failed")
            result = StepResult("FAILED", "This step hit an unexpected error and was stopped.", level=TaskLog.Level.ERROR)
        level = result.level if result.status != "FAILED" else TaskLog.Level.ERROR
        if result.status == "AWAITING_APPROVAL":
            step.output = result.output
            step.save(update_fields=("output",))
            log(task, result.message, agent=step.agent, step=step, level=TaskLog.Level.WARNING)
            _request_approval(task, step, result)
            return
        step.status = result.status
        step.output = result.output
        step.finished_at = timezone.now()
        step.save(update_fields=("status", "output", "finished_at"))
        log(task, result.message, agent=step.agent, step=step, level=level)
    task.refresh_from_db()
    if task.status == CommerceTask.Status.RUNNING:
        _finish(task)
