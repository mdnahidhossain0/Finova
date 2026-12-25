import uuid

from django.conf import settings
from django.db import models


class AuditEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=80)
    object_type = models.CharField(max_length=80)
    object_id = models.CharField(max_length=80)
    outcome = models.CharField(max_length=30)
    reason_code = models.CharField(max_length=80, blank=True)
    correlation_id = models.UUIDField(default=uuid.uuid4)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=("actor", "-created_at"), name="audit_actor_created_idx"),
            models.Index(fields=("action", "-created_at"), name="audit_action_created_idx"),
        ]


class OperationalRun(models.Model):
    kind = models.CharField(max_length=40)
    status = models.CharField(max_length=20)
    result = models.JSONField(default=dict)
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        permissions = [
            ("run_experiments", "Can run security experiments"),
            ("view_recovery_status", "Can view recovery status"),
        ]

