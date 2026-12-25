"""Plain-dict serializers. Counterparties are shown by public name and transfer key, never email."""

from django.conf import settings

from apps.accounts.models import IdentityVerification, Profile

from .http import iso, money


def serialize_kyc(user):
    verification = IdentityVerification.objects.filter(user=user).first()
    if verification is None:
        status = "NOT_SUBMITTED"
    else:
        status = verification.status
    return {
        "status": status,
        "approved": user.has_approved_kyc,
        "enforced": settings.KYC_ENFORCEMENT_ENABLED,
        "can_submit": verification is None or verification.status == IdentityVerification.Status.REJECTED,
        "rejection_reason": verification.rejection_reason if verification else "",
        "document_type": verification.document_type if verification else "",
        "document_last4": verification.document_number_last4 if verification else "",
        "submitted_at": iso(verification.submitted_at) if verification else None,
        "reviewed_at": iso(verification.reviewed_at) if verification else None,
    }


def serialize_local(user):
    """Rate for "about X locally" estimates; amounts themselves stay USD/USDT."""
    from apps.fx.services import ATTRIBUTION, currency_digits, local_context

    context = local_context(user)
    if not context:
        return None
    return {
        "currency": context["currency"],
        "per_usd": str(context["per_usd"].normalize()),
        "digits": currency_digits(context["currency"]),
        "updated_at": iso(context["provider_updated_at"]),
        "attribution": ATTRIBUTION,
    }


def serialize_user(user):
    profile, _ = Profile.objects.get_or_create(user=user)
    kyc = serialize_kyc(user)
    return {
        "email": user.email,
        "name": profile.display_name,
        "public_name": user.public_name,
        "transfer_key": profile.transfer_key,
        "is_verified": user.is_verified,
        "country": profile.country,
        "country_name": profile.country_name,
        "local_currency": serialize_local(user),
        "timezone": profile.timezone,
        "kyc": kyc,
        # Same rule the services enforce: active, verified email, and KYC when enforced.
        "can_move_money": user.is_active and user.is_verified and user.is_kyc_approved,
    }


def party(user):
    return {"name": user.public_name, "transfer_key": user.transfer_key}


def serialize_transfer(transfer, viewer):
    outgoing = transfer.sender_id == viewer.pk
    return {
        "id": str(transfer.pk),
        "direction": "OUT" if outgoing else "IN",
        "amount": money(transfer.amount_minor, transfer.currency),
        "status": transfer.status,
        "sender": party(transfer.sender),
        "recipient": party(transfer.recipient),
        "counterparty": party(transfer.recipient if outgoing else transfer.sender),
        "created_at": iso(transfer.created_at),
    }


def serialize_ledger_entry(entry):
    return {
        "id": entry.pk,
        "direction": entry.direction,
        "amount": money(entry.amount_minor, entry.currency),
        "transaction_type": entry.transaction.transaction_type,
        "status": entry.transaction.status,
        "created_at": iso(entry.created_at),
    }


def serialize_money_request(item, viewer):
    return {
        "id": str(item.pk),
        "role": "REQUESTER" if item.requester_id == viewer.pk else "PAYER",
        "requester": party(item.requester),
        "payer": party(item.payer),
        "amount": money(item.amount_minor, item.currency),
        "note": item.note,
        "status": item.status,
        "expires_at": iso(item.expires_at),
        "created_at": iso(item.created_at),
        "responded_at": iso(item.responded_at),
        "transfer_id": str(item.transfer_id) if item.transfer_id else None,
        "can_respond": item.payer_id == viewer.pk and item.status == item.Status.PENDING,
        "can_cancel": item.requester_id == viewer.pk and item.status == item.Status.PENDING,
    }


def serialize_withdrawal(item):
    return {
        "id": str(item.pk),
        "network": item.network,
        "destination": item.destination,
        "amount": money(item.amount_minor, "USDT"),
        "fee": money(item.fee_minor, "USDT"),
        "total": money(item.total_minor, "USDT"),
        "status": item.status,
        "status_label": item.get_status_display(),
        "tx_hash": item.tx_hash,
        "failure_reason": item.failure_reason,
        "created_at": iso(item.created_at),
        "updated_at": iso(item.updated_at),
    }


def serialize_deposit(item):
    return {
        "id": str(item.pk),
        "network": item.network,
        "amount": str(item.amount),
        "credited": money(item.credited_minor, "USDT"),
        "status": item.status,
        "status_label": item.get_status_display(),
        "tx_hash": item.tx_hash,
        "created_at": iso(item.created_at),
    }


def serialize_event(event):
    return {
        "id": str(event.pk),
        "action": event.action,
        "outcome": event.outcome,
        "reason_code": event.reason_code,
        "created_at": iso(event.created_at),
    }
