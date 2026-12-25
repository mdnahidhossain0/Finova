from django.core.exceptions import PermissionDenied
from django.db import transaction
from security.authorization import require_activity_access

from .models import BudgetEstimate
from .models import ProjectPlan


@transaction.atomic
def duplicate_estimate(*, estimate, owner):
    require_activity_access(owner)
    if estimate.owner != owner:
        raise PermissionDenied("Only the estimate owner can create a revision.")
    root = estimate.parent or estimate
    root = BudgetEstimate.objects.select_for_update().get(pk=root.pk)
    latest_version = root.revisions.order_by("-version").values_list("version", flat=True).first() or root.version
    return BudgetEstimate.objects.create(
        owner=owner,
        parent=root,
        version=latest_version + 1,
        title=estimate.title,
        scope_summary=estimate.scope_summary,
        currency=estimate.currency,
        low_estimate_minor=estimate.low_estimate_minor,
        typical_estimate_minor=estimate.typical_estimate_minor,
        high_estimate_minor=estimate.high_estimate_minor,
        line_items=estimate.line_items,
        assumptions=estimate.assumptions,
        exclusions=estimate.exclusions,
        confidence=estimate.confidence,
    )


def save_conversation_budget(*, conversation, owner, currency="USD"):
    require_activity_access(owner)
    if conversation.owner != owner:
        raise PermissionDenied("Only the conversation owner can save its budget.")
    estimate = BudgetEstimate.objects.create(
        owner=owner,
        title=conversation.title,
        scope_summary=conversation.messages.filter(role="USER").values_list("content", flat=True).first() or conversation.title,
        currency=currency,
        assumptions=["Draft created from an assistant conversation; add cited pricing before relying on it."],
        confidence=BudgetEstimate.Confidence.INSUFFICIENT,
    )
    estimate.sources.set(conversation.sources.all())
    return estimate


def save_conversation_plan(*, conversation, owner):
    require_activity_access(owner)
    if conversation.owner != owner:
        raise PermissionDenied("Only the conversation owner can save its plan.")
    return ProjectPlan.objects.create(
        owner=owner,
        title=conversation.title,
        summary=conversation.messages.filter(role="USER").values_list("content", flat=True).first() or conversation.title,
        next_actions=["Refine requirements and attach source-backed estimates."],
    )

