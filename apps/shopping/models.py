import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.wallet.models import PriceCurrency


class CatalogItem(models.Model):
    sku = models.CharField(max_length=60, unique=True)
    seller = models.CharField(max_length=120)
    title = models.CharField(max_length=180)
    variant = models.CharField(max_length=120, blank=True)
    price_minor = models.BigIntegerField(validators=[MinValueValidator(1)])
    currency = models.CharField(max_length=3, choices=PriceCurrency.choices)
    in_stock = models.BooleanField(default=True)
    observed_at = models.DateTimeField()
    source_url = models.URLField(max_length=1000, blank=True)
    checkout_supported = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(price_minor__gt=0), name="catalog_price_positive"),
            models.CheckConstraint(condition=models.Q(currency__in=PriceCurrency.values), name="catalog_currency_valid"),
        ]

    @property
    def display_price(self):
        return f"{self.price_minor // 100:,}.{self.price_minor % 100:02d} {self.currency}"


class Proposal(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING"
        APPROVED = "APPROVED"
        CONSUMED = "CONSUMED"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    snapshot = models.JSONField()
    fingerprint = models.CharField(max_length=64)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    expires_at = models.DateTimeField()
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class MockOrder(models.Model):
    class ProviderState(models.TextChoices):
        COMPLETED = "COMPLETED"
        DIRECT_LINK = "DIRECT_LINK"
        RECONCILIATION = "RECONCILIATION"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    proposal = models.OneToOneField(Proposal, on_delete=models.PROTECT)
    confirmation = models.CharField(max_length=80, unique=True)
    provider_state = models.CharField(max_length=20, choices=ProviderState.choices, default=ProviderState.COMPLETED)
    receipt = models.JSONField(default=dict)
    direct_url = models.URLField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
