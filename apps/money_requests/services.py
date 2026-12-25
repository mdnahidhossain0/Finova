from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_event
from apps.wallet.services import SUPPORTED_CURRENCIES, USDT_ONLY_MESSAGE, post_transfer
from security.authorization import require_activity_access

from .models import MoneyRequest


@transaction.atomic
def create_request(*, requester, payer, amount_minor, currency, note=""):
    require_activity_access(requester, verified_email=True)
    require_activity_access(payer)
    get_user_model().objects.select_for_update().get(pk=requester.pk)
    if requester == payer:
        raise ValidationError("Requester and payer must differ.")
    if currency not in SUPPORTED_CURRENCIES:
        raise ValidationError(USDT_ONLY_MESSAGE)
    if type(amount_minor) is not int or not 0 < amount_minor <= 9_000_000_000_000_000:
        raise ValidationError("A positive amount is required.")
    if not isinstance(note, str) or len(note) > 240:
        raise ValidationError("Note must contain at most 240 characters.")
    now = timezone.now()
    recent = MoneyRequest.objects.filter(requester=requester, created_at__gte=now - timedelta(days=1))
    if recent.count() >= 20 or recent.filter(created_at__gte=now - timedelta(hours=1)).count() >= 5:
        raise ValidationError("Money request rate limit exceeded.")
    request = MoneyRequest.objects.create(
        requester=requester,
        payer=payer,
        amount_minor=amount_minor,
        currency=currency,
        note=note,
        expires_at=now + timedelta(days=7),
    )
    record_event(actor=requester, action="money_request.created", obj=request, outcome="SUCCESS")
    return request


@transaction.atomic
def respond(*, request_id, actor, accept, step_up_verified=False):
    require_activity_access(actor)
    if type(accept) is not bool:
        raise ValidationError("Choose accept or decline.")
    request = MoneyRequest.objects.select_for_update().get(pk=request_id)
    if actor != request.payer:
        raise PermissionDenied("Only the payer can respond.")
    if request.status != MoneyRequest.Status.PENDING:
        raise ValidationError("Money request is no longer pending.")
    now = timezone.now()
    if request.expires_at <= now:
        request.status = MoneyRequest.Status.CANCELLED
        request.responded_at = now
        request.save(update_fields=("status", "responded_at"))
        raise ValidationError("Money request has expired.")
    request.responded_at = now
    if accept:
        request.transfer = post_transfer(
            sender=actor,
            recipient=request.requester,
            amount_minor=request.amount_minor,
            currency=request.currency,
            idempotency_key=f"money-request:{request.id}",
            step_up_verified=step_up_verified,
        )
        request.status = MoneyRequest.Status.ACCEPTED
    else:
        request.status = MoneyRequest.Status.DECLINED
    request.save(update_fields=("status", "transfer", "responded_at"))
    record_event(actor=actor, action="money_request.responded", obj=request, outcome=request.status)
    return request


@transaction.atomic
def cancel_request(*, request_id, actor):
    require_activity_access(actor)
    request = MoneyRequest.objects.select_for_update().get(pk=request_id)
    if actor != request.requester:
        raise PermissionDenied("Only the requester can cancel.")
    if request.status != MoneyRequest.Status.PENDING:
        raise ValidationError("Money request is no longer pending.")
    request.status = MoneyRequest.Status.CANCELLED
    request.responded_at = timezone.now()
    request.save(update_fields=("status", "responded_at"))
    record_event(actor=actor, action="money_request.cancelled", obj=request, outcome="CANCELLED")
    return request
