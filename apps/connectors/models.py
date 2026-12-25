"""Per-user connections to external platforms, and the built-in sandbox provider's own records.

Connection tokens are stored only as AES-GCM ciphertext (see crypto.py). The Sandbox* models
play the role of a third-party store's database so the OAuth flow, token checks, carts and
orders can be exercised end to end without real credentials. Sandbox orders never charge
anyone and never touch the Finova wallet.
"""

import uuid

from django.conf import settings
from django.db import models


class Connection(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Connected"
        REVOKED = "REVOKED", "Disconnected"
        ERROR = "ERROR", "Needs reconnecting"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="platform_connections", on_delete=models.PROTECT)
    provider = models.CharField(max_length=40)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    account_label = models.CharField(max_length=120, blank=True)
    scopes = models.JSONField(default=list)
    granted_capabilities = models.JSONField(default=list)
    access_token_ciphertext = models.BinaryField(default=b"")
    access_token_nonce = models.BinaryField(default=b"")
    refresh_token_ciphertext = models.BinaryField(default=b"")
    refresh_token_nonce = models.BinaryField(default=b"")
    key_version = models.CharField(max_length=20, blank=True)
    token_expires_at = models.DateTimeField(null=True, blank=True)
    connected_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-connected_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("owner", "provider"), condition=models.Q(status="ACTIVE"), name="connection_one_active_per_provider",
            ),
        ]
        indexes = [models.Index(fields=("owner", "status"), name="connection_owner_status_idx")]

    def __str__(self):
        return f"{self.provider} ({self.get_status_display()})"

    @property
    def spec(self):
        from .providers import get_spec

        return get_spec(self.provider)

    def allows(self, capability):
        return self.status == self.Status.ACTIVE and capability in (self.granted_capabilities or [])


class SandboxAccount(models.Model):
    """The user's account "at" a sandbox store. Survives reconnects, like a real store account."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="sandbox_accounts", on_delete=models.CASCADE)
    provider = models.CharField(max_length=40)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("owner", "provider"), name="sandbox_account_unique")]


class SandboxGrant(models.Model):
    """One authorization at the sandbox provider. Only SHA-256 hashes of codes and tokens are kept."""

    account = models.ForeignKey(SandboxAccount, related_name="grants", on_delete=models.CASCADE)
    scopes = models.JSONField(default=list)
    redirect_uri = models.CharField(max_length=500)
    code_hash = models.CharField(max_length=64, unique=True, null=True, blank=True)
    code_challenge = models.CharField(max_length=128)
    code_expires_at = models.DateTimeField()
    access_token_hash = models.CharField(max_length=64, unique=True, null=True, blank=True)
    access_expires_at = models.DateTimeField(null=True, blank=True)
    refresh_token_hash = models.CharField(max_length=64, unique=True, null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class SandboxCartLine(models.Model):
    account = models.ForeignKey(SandboxAccount, related_name="cart_lines", on_delete=models.CASCADE)
    sku = models.CharField(max_length=60)
    title = models.CharField(max_length=180)
    quantity = models.PositiveSmallIntegerField(default=1)
    unit_price_usd_minor = models.BigIntegerField()
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("added_at", "pk")
        constraints = [
            models.UniqueConstraint(fields=("account", "sku"), name="sandbox_cart_line_unique"),
            models.CheckConstraint(condition=models.Q(quantity__gte=1, quantity__lte=20), name="sandbox_cart_quantity_range"),
            models.CheckConstraint(condition=models.Q(unit_price_usd_minor__gt=0), name="sandbox_cart_price_positive"),
        ]


class SandboxOrder(models.Model):
    """A simulated order or booking hold. Nothing is charged and no Finova funds move."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(SandboxAccount, related_name="orders", on_delete=models.CASCADE)
    kind = models.CharField(max_length=20, default="ORDER")
    lines = models.JSONField(default=list)
    total_usd_minor = models.BigIntegerField()
    confirmation = models.CharField(max_length=40, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
