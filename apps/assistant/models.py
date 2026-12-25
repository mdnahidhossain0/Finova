import uuid

from django.conf import settings
from django.db import models


class Conversation(models.Model):
    class Intent(models.TextChoices):
        PURCHASE = "PURCHASE"
        SERVICE = "SERVICE"
        BUDGET = "BUDGET"
        PROJECT_PLAN = "PROJECT_PLAN"
        COMPARE = "COMPARE"
        CONTINUE = "CONTINUE"
        UNKNOWN = "UNKNOWN"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE"
        WAITING = "WAITING"
        COMPLETE = "COMPLETE"
        FAILED = "FAILED"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="assistant_conversations", on_delete=models.PROTECT)
    title = models.CharField(max_length=160)
    intent = models.CharField(max_length=20, choices=Intent.choices, default=Intent.UNKNOWN)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    requirements = models.JSONField(default=dict)
    clarification_count = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    starred_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-updated_at",)
        constraints = [models.CheckConstraint(condition=models.Q(clarification_count__lte=2), name="conversation_question_limit")]
        indexes = [models.Index(fields=("owner", "deleted_at", "-updated_at"), name="conversation_owner_recent_idx")]


class Message(models.Model):
    class Role(models.TextChoices):
        USER = "USER"
        ASSISTANT = "ASSISTANT"
        SYSTEM = "SYSTEM"

    conversation = models.ForeignKey(Conversation, related_name="messages", on_delete=models.CASCADE)
    role = models.CharField(max_length=20, choices=Role.choices)
    content = models.TextField(max_length=8000)
    metadata = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("created_at", "pk")
        indexes = [models.Index(fields=("conversation", "-created_at", "-id"), name="message_conversation_idx")]


class PartnerApp(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        ACTIVE = "ACTIVE", "Active"
        PAUSED = "PAUSED", "Paused"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    description = models.CharField(max_length=280)
    category = models.CharField(max_length=80, blank=True)
    catalog_seller = models.CharField(max_length=120, help_text="Exact seller name used by approved catalog items.")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    purchase_enabled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name

