import uuid

from django.conf import settings
from django.db import models

from apps.wallet.models import PriceCurrency


class BudgetEstimate(models.Model):
    class Confidence(models.TextChoices):
        INSUFFICIENT = "INSUFFICIENT"
        LOW = "LOW"
        MEDIUM = "MEDIUM"
        HIGH = "HIGH"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="budget_estimates", on_delete=models.PROTECT)
    parent = models.ForeignKey("self", null=True, blank=True, related_name="revisions", on_delete=models.PROTECT)
    version = models.PositiveIntegerField(default=1)
    title = models.CharField(max_length=160)
    scope_summary = models.TextField(max_length=2000)
    currency = models.CharField(max_length=3, choices=PriceCurrency.choices)
    low_estimate_minor = models.BigIntegerField(null=True, blank=True)
    typical_estimate_minor = models.BigIntegerField(null=True, blank=True)
    high_estimate_minor = models.BigIntegerField(null=True, blank=True)
    line_items = models.JSONField(default=list)
    assumptions = models.JSONField(default=list)
    exclusions = models.JSONField(default=list)
    sources = models.ManyToManyField("research.ResearchSource", blank=True, related_name="estimates")
    confidence = models.CharField(max_length=20, choices=Confidence.choices, default=Confidence.INSUFFICIENT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(fields=("parent", "version"), condition=models.Q(parent__isnull=False), name="budget_revision_unique"),
            models.CheckConstraint(condition=models.Q(low_estimate_minor__isnull=True) | models.Q(low_estimate_minor__gte=0), name="budget_low_nonnegative"),
            models.CheckConstraint(condition=models.Q(typical_estimate_minor__isnull=True) | models.Q(typical_estimate_minor__gte=0), name="budget_typical_nonnegative"),
            models.CheckConstraint(condition=models.Q(high_estimate_minor__isnull=True) | models.Q(high_estimate_minor__gte=0), name="budget_high_nonnegative"),
        ]
        indexes = [models.Index(fields=("owner", "-created_at"), name="budget_owner_created_idx")]


class ProjectPlan(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="project_plans", on_delete=models.PROTECT)
    title = models.CharField(max_length=160)
    summary = models.TextField(max_length=2000)
    requirements = models.JSONField(default=list)
    deliverables = models.JSONField(default=list)
    dependencies = models.JSONField(default=list)
    risks = models.JSONField(default=list)
    next_actions = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)

