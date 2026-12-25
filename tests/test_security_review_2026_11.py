"""Regression tests for the November 2026 security review (docs/SECURITY_REVIEW_2026-11.md)."""

from datetime import timedelta

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import IdentityVerification
from apps.accounts.tokens import email_verification_token
from apps.agentguard.models import AgentTask, ConditionalPayment, TaskArtifact, TaskPolicyVersion, VerificationRun
from apps.agentguard.services import fund_payment, open_dispute, resolve_dispute
from apps.wallet.models import WalletAccount
from apps.wallet.services import ensure_wallets, post_transfer, transfer_limit_status

pytestmark = pytest.mark.django_db(transaction=True)

PASSWORD = "Review-pass-2026"


def _user(email, **extra):
    user = get_user_model().objects.create_user(email=email, password=PASSWORD, is_verified=True, **extra)
    ensure_wallets(user)
    return user


def _fund_wallet(user, amount_minor):
    WalletAccount.objects.filter(owner=user, currency="USDT").update(balance_minor=amount_minor)


def _task(owner, worker, budget_minor):
    task = AgentTask.objects.create(
        owner=owner, worker=worker, title="Review task", deadline=timezone.now() + timedelta(days=1),
        status=AgentTask.Status.READY,
    )
    TaskPolicyVersion.objects.create(
        task=task, version=1, max_spend_minor=budget_minor, currency="USDT",
        allowed_tools=["catalog.search"], allowed_actions=["purchase"], allowed_recipient_ids=[str(worker.pk)],
    )
    return task


@pytest.fixture
def parties():
    owner = _user("sr-owner@example.test")
    worker = _user("sr-worker@example.test")
    _fund_wallet(owner, 500_000)
    return owner, worker


def _verified_funded_task(owner, worker, amount_minor=5_000):
    task = _task(owner, worker, amount_minor)
    TaskArtifact.objects.create(task=task, submitted_by=worker, text="Done", sha256="0" * 64)
    VerificationRun.objects.create(task=task, verdict="PASS", required_checks_passed=True)
    fund_payment(task=task, amount_minor=amount_minor, currency="USDT", idempotency_key=f"task:{task.pk}")
    return task


# SR-01: web task funding and release moved money without the password step-up the API and
# every other web money movement require.


def test_web_task_release_requires_current_password(client, parties):
    owner, worker = parties
    task = _verified_funded_task(owner, worker)
    client.force_login(owner)
    assert b'name="password"' in client.get(reverse("agentguard:detail", args=[task.pk])).content

    client.post(reverse("agentguard:release", args=[task.pk]))
    assert ConditionalPayment.objects.get(task=task).status == ConditionalPayment.Status.FUNDED

    client.post(reverse("agentguard:release", args=[task.pk]), {"password": "wrong-password-123"})
    assert ConditionalPayment.objects.get(task=task).status == ConditionalPayment.Status.FUNDED

    client.post(reverse("agentguard:release", args=[task.pk]), {"password": PASSWORD})
    assert ConditionalPayment.objects.get(task=task).status == ConditionalPayment.Status.RELEASED


def test_web_task_funding_requires_current_password(client, parties):
    owner, worker = parties
    task = _task(owner, worker, 5_000)
    client.force_login(owner)
    assert b'name="password"' in client.get(reverse("agentguard:detail", args=[task.pk])).content

    client.post(reverse("agentguard:fund", args=[task.pk]), {"amount": "50.00"})
    client.post(reverse("agentguard:fund", args=[task.pk]), {"amount": "50.00", "password": "wrong-password-123"})
    assert not ConditionalPayment.objects.filter(task=task).exists()
    assert WalletAccount.objects.get(owner=owner, currency="USDT").reserved_minor == 0

    client.post(reverse("agentguard:fund", args=[task.pk]), {"amount": "50.00", "password": PASSWORD})
    assert ConditionalPayment.objects.get(task=task).amount_minor == 5_000


def test_web_task_password_checks_are_rate_limited(client, parties, settings):
    owner, worker = parties
    task = _verified_funded_task(owner, worker)
    settings.RATE_LIMIT_ENABLED = True
    cache.clear()
    client.force_login(owner)
    try:
        statuses = [
            client.post(reverse("agentguard:release", args=[task.pk]), {"password": "wrong-password-123"}).status_code
            for _ in range(11)
        ]
    finally:
        cache.clear()
    assert statuses[-1] == 429


# SR-02: task holds moved any amount to another user without counting toward the daily
# transfer limit that internal transfers and withdrawals share.


def test_task_funding_counts_toward_daily_transfer_limit(parties):
    owner, worker = parties
    big = _task(owner, worker, 200_000)
    with pytest.raises(ValidationError, match="Daily transfer limit"):
        fund_payment(task=big, amount_minor=150_000, currency="USDT", idempotency_key=f"task:{big.pk}")
    assert WalletAccount.objects.get(owner=owner, currency="USDT").reserved_minor == 0

    first = _task(owner, worker, 60_000)
    fund_payment(task=first, amount_minor=60_000, currency="USDT", idempotency_key=f"task:{first.pk}")
    assert transfer_limit_status(owner)["USDT"]["sent_minor"] == 60_000
    with pytest.raises(ValidationError, match="Daily transfer limit"):
        post_transfer(
            sender=owner, recipient=worker, amount_minor=50_000, currency="USDT",
            idempotency_key="after-task-hold", step_up_verified=True,
        )


def test_refunded_task_hold_frees_the_daily_limit(parties):
    owner, worker = parties
    operator = _user("sr-operator@example.test", is_staff=True)
    operator.user_permissions.add(Permission.objects.get(codename="resolve_dispute"))
    operator = get_user_model().objects.get(pk=operator.pk)
    task = _task(owner, worker, 90_000)
    payment = fund_payment(task=task, amount_minor=90_000, currency="USDT", idempotency_key=f"task:{task.pk}")
    open_dispute(payment=payment, actor=owner, reason="Not delivered")
    resolve_dispute(payment=payment, operator=operator, outcome=ConditionalPayment.Status.REFUNDED, reason="Refund")
    assert transfer_limit_status(owner)["USDT"]["sent_minor"] == 0


# SR-03: a dispute operator could settle a dispute they are a party to.


@pytest.mark.parametrize("role", ["owner", "worker"])
def test_dispute_party_cannot_resolve_own_dispute(parties, role):
    owner, worker = parties
    resolver = owner if role == "owner" else worker
    resolver.is_staff = True
    resolver.save(update_fields=["is_staff"])
    resolver.user_permissions.add(Permission.objects.get(codename="resolve_dispute"))
    resolver = get_user_model().objects.get(pk=resolver.pk)
    task = _task(owner, worker, 5_000)
    payment = fund_payment(task=task, amount_minor=5_000, currency="USDT", idempotency_key=f"task:{task.pk}")
    open_dispute(payment=payment, actor=worker, reason="Paid late")
    outcome = ConditionalPayment.Status.REFUNDED if role == "owner" else ConditionalPayment.Status.RELEASED
    with pytest.raises(PermissionDenied):
        resolve_dispute(payment=payment, operator=resolver, outcome=outcome, reason="Self-serving")
    assert ConditionalPayment.objects.get(pk=payment.pk).status == ConditionalPayment.Status.DISPUTED


# SR-04: KYC bulk approve and reject actions were offered to staff with view-only access.


def _pending_kyc(user):
    return IdentityVerification.objects.create(
        user=user, legal_name="Review Person", date_of_birth="1990-01-01", country_code="US",
        document_type=IdentityVerification.DocumentType.PASSPORT,
        document_number_ciphertext=b"x", document_number_nonce=b"y", document_number_last4="1234",
    )


def test_kyc_bulk_actions_require_change_permission(client):
    applicant = _user("sr-applicant@example.test")
    verification = _pending_kyc(applicant)
    viewer = _user("sr-viewer@example.test", is_staff=True)
    viewer.user_permissions.add(Permission.objects.get(codename="view_identityverification"))
    viewer = get_user_model().objects.get(pk=viewer.pk)

    model_admin = admin.site._registry[IdentityVerification]
    request = RequestFactory().get("/admin/accounts/identityverification/")
    request.user = viewer
    actions = model_admin.get_actions(request)
    assert "approve_selected" not in actions and "reject_selected" not in actions

    client.force_login(viewer)
    client.post(
        reverse("admin:accounts_identityverification_changelist"),
        {"action": "approve_selected", "_selected_action": [str(verification.pk)]},
    )
    verification.refresh_from_db()
    assert verification.status == IdentityVerification.Status.PENDING


def test_kyc_bulk_actions_still_work_with_change_permission(client):
    applicant = _user("sr-applicant2@example.test")
    verification = _pending_kyc(applicant)
    reviewer = _user("sr-reviewer@example.test", is_staff=True)
    reviewer.user_permissions.add(
        Permission.objects.get(codename="view_identityverification"),
        Permission.objects.get(codename="change_identityverification"),
    )
    client.force_login(reviewer)
    client.post(
        reverse("admin:accounts_identityverification_changelist"),
        {"action": "approve_selected", "_selected_action": [str(verification.pk)]},
    )
    verification.refresh_from_db()
    assert verification.status == IdentityVerification.Status.APPROVED


# SR-06: request bodies, including file uploads, had no overall size cap.


def test_oversized_requests_are_rejected_before_parsing(client, settings):
    settings.MAX_REQUEST_BYTES = 1024
    user = _user("sr-uploader@example.test")
    client.force_login(user)
    body = b"x" * 2048
    web = client.generic("POST", reverse("accounts:kyc"), body, content_type="application/octet-stream")
    api = client.generic("POST", "/api/v1/kyc/", body, content_type="application/octet-stream")
    assert web.status_code == 413
    assert api.status_code == 413 and api.json()["error"]["code"] == "too_large"
    assert client.post(reverse("accounts:kyc"), {"legal_name": "x"}).status_code != 413


# SR-05: email verification tokens shared the password-reset token salt.


def test_email_verification_tokens_use_their_own_salt():
    assert email_verification_token.key_salt != PasswordResetTokenGenerator.key_salt
