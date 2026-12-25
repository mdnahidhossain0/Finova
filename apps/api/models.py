import uuid

from django.conf import settings
from django.db import models


class MobileSession(models.Model):
    """One signed-in device. Only SHA-256 digests of its tokens are stored."""

    class Platform(models.TextChoices):
        IOS = "ios", "iOS"
        ANDROID = "android", "Android"
        OTHER = "other", "Other"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="mobile_sessions", on_delete=models.CASCADE)
    device_name = models.CharField(max_length=80, blank=True)
    platform = models.CharField(max_length=10, choices=Platform.choices, default=Platform.OTHER)
    access_token_hash = models.CharField(max_length=64, unique=True)
    access_expires_at = models.DateTimeField()
    refresh_token_hash = models.CharField(max_length=64, unique=True)
    refresh_expires_at = models.DateTimeField()
    # The refresh token this one replaced. Presenting it again means it leaked.
    previous_refresh_hash = models.CharField(max_length=64, blank=True, db_index=True)
    # Ties the session to the password: changing it invalidates every device.
    auth_hash = models.CharField(max_length=128)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoke_reason = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=("user", "revoked_at"), name="mobile_session_user_idx")]

    def __str__(self):
        return f"{self.get_platform_display()} session {self.pk}"
