import base64

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse

from apps.accounts.kyc import decrypt_document_number
from apps.accounts.models import IdentityVerification
from apps.audit.models import AuditEvent

from .kyc_media import media


pytestmark = pytest.mark.django_db
KYC_KEY = base64.b64encode(b"k" * 32).decode()


@override_settings(KYC_ENFORCEMENT_ENABLED=True, KYC_DATA_KEY=KYC_KEY)
def test_unapproved_user_can_browse_but_cannot_perform_activity(client):
    user = get_user_model().objects.create_user(
        email="kyc-user@example.com",
        password="Identity-pass-9",
        is_verified=True,
    )
    client.force_login(user)

    dashboard = client.get(reverse("dashboard"))
    blocked = client.post(reverse("wallet:transfer_new"), {"recipient_key": "AW-NOT-USED", "amount": "1.00", "currency": "USD"})
    profile = client.get(reverse("accounts:profile"))
    kyc = client.get(reverse("accounts:kyc"))

    assert dashboard.status_code == 200
    assert b"View-only access" in dashboard.content
    assert b">Wallet Overview</a>" in dashboard.content
    assert blocked.status_code == 302
    assert blocked.url == f"{reverse('accounts:kyc')}?required=activity"
    assert profile.status_code == 200
    assert kyc.status_code == 200
    assert b"Submit for review" in kyc.content
    assert b"KYC verification" in profile.content
    assert b"account-name-unverified" in profile.content
    assert b"account-kyc-required" in profile.content


@override_settings(KYC_ENFORCEMENT_ENABLED=True, KYC_DATA_KEY=KYC_KEY)
def test_submission_is_encrypted_and_admin_can_approve(client):
    model = get_user_model()
    user = model.objects.create_user(email="kyc-submit@example.com", password="Identity-pass-9", is_verified=True)
    admin = model.objects.create_superuser(email="kyc-admin@example.com", password="Admin-pass-9", is_verified=True)
    client.force_login(user)

    response = client.post(
        reverse("accounts:kyc"),
        {
            "legal_name": "Nadia Rahman",
            "date_of_birth": "1994-03-12",
            "country_code": "bd",
            "document_type": "NATIONAL_ID",
            "document_number": "BD-1234-567890",
            "consent": "on",
            **media("NATIONAL_ID"),
        },
    )
    verification = IdentityVerification.objects.get(user=user)

    assert response.status_code == 302
    assert verification.status == IdentityVerification.Status.PENDING
    assert verification.country_code == "BD"
    assert verification.document_number_last4 == "7890"
    assert b"BD-1234-567890" not in bytes(verification.document_number_ciphertext)
    assert decrypt_document_number(verification) == "BD-1234-567890"
    assert AuditEvent.objects.filter(actor=user, action="kyc.submitted", outcome="PENDING").exists()

    client.force_login(admin)
    response = client.post(
        reverse("admin:accounts_identityverification_changelist"),
        {"action": "approve_selected", "_selected_action": str(verification.pk), "index": "0"},
    )
    verification.refresh_from_db()

    assert response.status_code == 302
    assert verification.status == IdentityVerification.Status.APPROVED
    assert verification.reviewed_by == admin
    assert AuditEvent.objects.filter(actor=admin, action="kyc.reviewed", outcome="APPROVED").exists()

    client.force_login(user)
    dashboard = client.get(reverse("dashboard"))
    assert dashboard.status_code == 200
    assert b"account-kyc-required" not in dashboard.content


@override_settings(KYC_ENFORCEMENT_ENABLED=True, KYC_DATA_KEY=KYC_KEY)
def test_rejected_user_can_correct_and_resubmit(client):
    model = get_user_model()
    user = model.objects.create_user(email="kyc-retry@example.com", password="Identity-pass-9", is_verified=True)
    admin = model.objects.create_superuser(email="reviewer@example.com", password="Admin-pass-9", is_verified=True)
    verification = IdentityVerification.objects.create(
        user=user,
        legal_name="Wrong Name",
        date_of_birth="1990-01-01",
        country_code="BD",
        document_type=IdentityVerification.DocumentType.PASSPORT,
        document_number_nonce=b"0" * 12,
        document_number_ciphertext=b"encrypted",
        document_number_last4="0000",
    )
    client.force_login(admin)
    client.post(
        reverse("admin:accounts_identityverification_changelist"),
        {"action": "reject_selected", "_selected_action": str(verification.pk), "index": "0"},
    )
    verification.refresh_from_db()
    assert verification.status == IdentityVerification.Status.REJECTED

    client.force_login(user)
    response = client.post(
        reverse("accounts:kyc"),
        {
            "legal_name": "Correct Name",
            "date_of_birth": "1990-01-01",
            "country_code": "BD",
            "document_type": "PASSPORT",
            "document_number": "P-99887766",
            "consent": "on",
            **media("PASSPORT"),
        },
    )
    verification.refresh_from_db()

    assert response.status_code == 302
    assert verification.status == IdentityVerification.Status.PENDING
    assert verification.legal_name == "Correct Name"
    assert verification.rejection_reason == ""
    assert verification.reviewed_by is None
