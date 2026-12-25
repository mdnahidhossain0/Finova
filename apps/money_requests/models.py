import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.wallet.models import Currency, Transfer


class MoneyRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING"
        ACCEPTED = "ACCEPTED"
        DECLINED = "DECLINED"
        CANCELLED = "CANCELLED"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="sent_money_requests", on_delete=models.PROTECT)
    payer = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="received_money_requests", on_delete=models.PROTECT)
    amount_minor = models.BigIntegerField(validators=[MinValueValidator(1)])
    currency = models.CharField(max_length=4, choices=Currency.choices)
    note = models.CharField(max_length=240, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    expires_at = models.DateTimeField()
    transfer = models.OneToOneField(Transfer, null=True, blank=True, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(amount_minor__gt=0), name="request_amount_positive"),
            models.CheckConstraint(condition=~models.Q(requester=models.F("payer")), name="request_parties_differ"),
            models.CheckConstraint(condition=models.Q(currency__in=Currency.values), name="request_currency_valid"),
            models.CheckConstraint(condition=models.Q(status__in=("PENDING", "ACCEPTED", "DECLINED", "CANCELLED")), name="request_status_valid"),
            models.CheckConstraint(
                condition=~models.Q(status="ACCEPTED") | models.Q(transfer__isnull=False),
                name="accepted_request_has_transfer",
            ),
        ]
        indexes = [
            models.Index(fields=("requester", "-created_at"), name="request_owner_created_idx"),
            models.Index(fields=("payer", "status", "-created_at"), name="request_payer_status_idx"),
        ]
