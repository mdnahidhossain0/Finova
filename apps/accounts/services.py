"""Account actions shared by the web views and the mobile API."""

from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_event

from .kyc import encrypt_document_number
from .models import IdentityVerification, User


def locked_verification(user):
    """Lock the user row and return the current KYC record, if any.

    Locking the parent serializes first submissions even when no KYC row exists yet.
    Call inside a transaction.
    """
    User.objects.select_for_update().get(pk=user.pk)
    return IdentityVerification.objects.select_for_update().filter(user=user).first()


def submit_identity_verification(*, user, cleaned_data, media_files, media_types):
    """Store an encrypted KYC submission (details, document photos, face video) for review.

    `media_files` / `media_types` come from IdentityVerificationForm (validated uploads and
    their sniffed content types). Raises ImproperlyConfigured when the KYC encryption key is
    missing. Call inside a transaction after `locked_verification` allowed a (re)submission.
    """
    from .kyc_checks import queue_check
    from .kyc_media import purge_superseded, store

    nonce, ciphertext, last4 = encrypt_document_number(
        user_id=user.pk,
        document_number=cleaned_data["document_number"],
    )
    verification, _ = IdentityVerification.objects.update_or_create(
        user=user,
        defaults={
            "legal_name": cleaned_data["legal_name"].strip(),
            "date_of_birth": cleaned_data["date_of_birth"],
            "country_code": cleaned_data["country_code"],
            "document_type": cleaned_data["document_type"],
            "document_number_nonce": nonce,
            "document_number_ciphertext": ciphertext,
            "document_number_last4": last4,
            "status": IdentityVerification.Status.PENDING,
            "submitted_at": timezone.now(),
            "consented_at": timezone.now(),
            "rejection_reason": "",
            "reviewed_at": None,
            "reviewed_by": None,
        },
    )
    # A resubmission replaces the earlier photos and video.
    purge_superseded(verification)
    for kind, upload in media_files.items():
        store(verification=verification, kind=kind, upload=upload, content_type=media_types[kind])
    record_event(
        actor=user, action="kyc.submitted", obj=verification, outcome="PENDING",
        metadata={"media": sorted(media_files)},
    )
    queue_check(verification)
    return verification


@transaction.atomic
def deactivate_account(*, user):
    """Remove account access and optional profile data. Financial records stay, pseudonymized."""
    from apps.assistant.services import delete_conversation

    for conversation in user.assistant_conversations.filter(deleted_at__isnull=True):
        delete_conversation(conversation=conversation, actor=user)
    # Identity photos and face video are not kept once the account is closed.
    from .kyc_media import purge_superseded

    for verification in IdentityVerification.objects.filter(user=user):
        purge_superseded(verification)
    if hasattr(user, "profile"):
        user.profile.delete()
    user.email = f"deleted-{user.pk}@anonymous.invalid"
    user.is_active = False
    user.is_verified = False
    user.first_name = ""
    user.last_name = ""
    user.set_unusable_password()
    user.save(update_fields=("email", "is_active", "is_verified", "password", "first_name", "last_name"))
    record_event(actor=user, action="account.deactivated", obj=user, outcome="SUCCESS")
    return user
