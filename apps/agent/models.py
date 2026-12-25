"""Autonomous commerce tasks: plan, steps, execution log, approvals, notifications, memory.

The agent may search and compare on its own. Anything that changes state at a platform (cart,
order, booking, calendar event) becomes an ApprovalRequest with a fingerprinted snapshot and
runs only after the owner approves that exact snapshot. Nothing here moves wallet funds.
"""

import uuid

from django.conf import settings
from django.db import models


class AgentPreference(models.Model):
    class Priority(models.TextChoices):
        BALANCED = "BALANCED", "Best overall value"
        PRICE = "PRICE", "Lowest price"
        RATING = "RATING", "Highest rating"
        DELIVERY = "DELIVERY", "Fastest delivery"

    owner = models.OneToOneField(settings.AUTH_USER_MODEL, related_name="agent_preference", on_delete=models.CASCADE)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.BALANCED)
    favorite_brands = models.JSONField(default=list, blank=True)
    avoided_brands = models.JSONField(default=list, blank=True)
    preferred_providers = models.JSONField(default=list, blank=True)
    # The agent never proposes a single cart, order or booking above this amount (USD cents).
    spend_cap_usd_minor = models.BigIntegerField(null=True, blank=True)
    auto_search = models.BooleanField(default=True, help_text="Run search and comparison as soon as a task is planned.")
    remember_history = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(spend_cap_usd_minor__isnull=True) | models.Q(spend_cap_usd_minor__gt=0),
                name="agent_spend_cap_positive",
            ),
        ]


class ShoppingMemory(models.Model):
    class Kind(models.TextChoices):
        SEARCHED = "SEARCHED", "Searched"
        CHOSEN = "CHOSEN", "Recommended"
        ADDED_TO_CART = "ADDED_TO_CART", "Added to cart"
        ORDERED = "ORDERED", "Ordered"
        DECLINED = "DECLINED", "Declined"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="shopping_memories", on_delete=models.CASCADE)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    summary = models.CharField(max_length=240)
    data = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        indexes = [models.Index(fields=("owner", "-created_at"), name="shopping_memory_owner_idx")]


class CommerceTask(models.Model):
    class Status(models.TextChoices):
        PLANNED = "PLANNED", "Planned"
        RUNNING = "RUNNING", "Running"
        AWAITING_APPROVAL = "AWAITING_APPROVAL", "Waiting for your approval"
        COMPLETED = "COMPLETED", "Completed"
        FAILED = "FAILED", "Failed"
        CANCELLED = "CANCELLED", "Cancelled"

    ACTIVE_STATUSES = (Status.PLANNED, Status.RUNNING, Status.AWAITING_APPROVAL)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="commerce_tasks", on_delete=models.PROTECT)
    conversation = models.ForeignKey(
        "assistant.Conversation", null=True, blank=True, related_name="commerce_tasks", on_delete=models.SET_NULL,
    )
    request = models.TextField(max_length=2000)
    title = models.CharField(max_length=160)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNED)
    planner = models.CharField(max_length=10, default="rules")
    plan = models.JSONField(default=dict)
    result = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=("owner", "-created_at"), name="commerce_task_owner_idx")]

    def __str__(self):
        return self.title

    @property
    def is_active(self):
        return self.status in self.ACTIVE_STATUSES


class TaskStep(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        RUNNING = "RUNNING", "Running"
        AWAITING_APPROVAL = "AWAITING_APPROVAL", "Waiting for approval"
        DONE = "DONE", "Done"
        SKIPPED = "SKIPPED", "Skipped"
        REJECTED = "REJECTED", "Declined"
        FAILED = "FAILED", "Failed"

    task = models.ForeignKey(CommerceTask, related_name="steps", on_delete=models.CASCADE)
    position = models.PositiveSmallIntegerField()
    agent = models.CharField(max_length=20)
    title = models.CharField(max_length=160)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    requires_approval = models.BooleanField(default=False)
    connection = models.ForeignKey("connectors.Connection", null=True, blank=True, on_delete=models.SET_NULL)
    input = models.JSONField(default=dict, blank=True)
    output = models.JSONField(default=dict, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("position",)
        constraints = [models.UniqueConstraint(fields=("task", "position"), name="task_step_position_unique")]

    @property
    def agent_label(self):
        from .agents import AGENT_LABELS

        return AGENT_LABELS.get(self.agent, self.agent)


class TaskLog(models.Model):
    class Level(models.TextChoices):
        INFO = "INFO", "Info"
        SUCCESS = "SUCCESS", "Success"
        WARNING = "WARNING", "Warning"
        ERROR = "ERROR", "Error"

    task = models.ForeignKey(CommerceTask, related_name="logs", on_delete=models.CASCADE)
    step = models.ForeignKey(TaskStep, null=True, blank=True, related_name="logs", on_delete=models.SET_NULL)
    level = models.CharField(max_length=10, choices=Level.choices, default=Level.INFO)
    agent = models.CharField(max_length=20)
    message = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "pk")

    @property
    def agent_label(self):
        from .agents import AGENT_LABELS

        return AGENT_LABELS.get(self.agent, self.agent)


class ApprovalRequest(models.Model):
    class Action(models.TextChoices):
        CART_ADD = "CART_ADD", "Add to cart"
        ORDER_PLACE = "ORDER_PLACE", "Place order"
        BOOKING_HOLD = "BOOKING_HOLD", "Hold booking"
        PROPOSAL_CREATE = "PROPOSAL_CREATE", "Prepare Finova purchase"
        CALENDAR_CREATE = "CALENDAR_CREATE", "Create calendar event"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Waiting for you"
        APPROVED = "APPROVED", "Approved"
        EXECUTED = "EXECUTED", "Done"
        REJECTED = "REJECTED", "Declined"
        EXPIRED = "EXPIRED", "Expired"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    task = models.ForeignKey(CommerceTask, related_name="approvals", on_delete=models.CASCADE)
    step = models.ForeignKey(TaskStep, related_name="approvals", on_delete=models.CASCADE)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="agent_approvals", on_delete=models.PROTECT)
    action = models.CharField(max_length=20, choices=Action.choices)
    connection = models.ForeignKey("connectors.Connection", null=True, blank=True, on_delete=models.SET_NULL)
    snapshot = models.JSONField()
    fingerprint = models.CharField(max_length=64)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    result = models.JSONField(default=dict, blank=True)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(fields=("step",), condition=models.Q(status="PENDING"), name="approval_one_pending_per_step"),
        ]


class Notification(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="agent_notifications", on_delete=models.CASCADE)
    task = models.ForeignKey(CommerceTask, null=True, blank=True, related_name="notifications", on_delete=models.CASCADE)
    level = models.CharField(max_length=10, default="INFO")
    title = models.CharField(max_length=160)
    body = models.CharField(max_length=500, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        indexes = [models.Index(fields=("owner", "read_at"), name="agent_notification_unread_idx")]
