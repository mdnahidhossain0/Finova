from django.contrib import admin
from security.admin import ReadOnlyRecordAdmin

from .models import (
    AcceptanceCriterion,
    ActionIntent,
    AgentTask,
    BudgetReservation,
    ConditionalPayment,
    TaskArtifact,
    TaskPolicyVersion,
    VerificationRun,
)


@admin.register(AgentTask)
class AgentTaskAdmin(ReadOnlyRecordAdmin):
    list_display = ("title", "owner", "worker", "status", "deadline", "created_at")
    list_filter = ("status",)
    search_fields = ("title", "owner__email", "worker__email")
    ordering = ("-created_at",)


@admin.register(TaskPolicyVersion)
class TaskPolicyVersionAdmin(ReadOnlyRecordAdmin):
    list_display = ("task", "version", "max_spend_minor", "currency", "is_active", "created_at")
    list_filter = ("currency", "is_active")
    ordering = ("task", "-version")


@admin.register(ActionIntent)
class ActionIntentAdmin(ReadOnlyRecordAdmin):
    list_display = ("task", "action_type", "tool", "amount_minor", "currency", "status", "created_at")
    list_filter = ("status", "currency", "action_type")
    ordering = ("-created_at",)


@admin.register(BudgetReservation)
class BudgetReservationAdmin(ReadOnlyRecordAdmin):
    list_display = ("task", "intent", "amount_minor", "status", "created_at")
    list_filter = ("status",)
    ordering = ("-created_at",)


@admin.register(TaskArtifact)
class TaskArtifactAdmin(ReadOnlyRecordAdmin):
    list_display = ("task", "submitted_by", "sha256", "created_at")
    ordering = ("-created_at",)


@admin.register(VerificationRun)
class VerificationRunAdmin(ReadOnlyRecordAdmin):
    list_display = ("task", "verdict", "required_checks_passed", "created_at")
    list_filter = ("verdict", "required_checks_passed")
    ordering = ("-created_at",)


@admin.register(AcceptanceCriterion)
class AcceptanceCriterionAdmin(ReadOnlyRecordAdmin):
    list_display = ("task", "description", "required", "created_at")
    list_filter = ("required",)


@admin.register(ConditionalPayment)
class ConditionalPaymentAdmin(ReadOnlyRecordAdmin):
    list_display = ("task", "status", "amount_minor", "currency", "created_at")
    list_filter = ("status", "currency")
    ordering = ("-created_at",)
