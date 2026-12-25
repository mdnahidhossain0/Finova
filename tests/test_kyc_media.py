"""KYC document photos and face video: validation, encryption, review, retention and checks."""

import base64
import shutil
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from cryptography.exceptions import InvalidTag
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.accounts import kyc_checks, kyc_media
from apps.accounts.models import IdentityCheck, IdentityMedia, IdentityVerification
from apps.accounts.services import deactivate_account, locked_verification, submit_identity_verification
from apps.accounts.forms import IdentityVerificationForm
from apps.audit.models import AuditEvent

from .kyc_media import JPEG, MP4, PNG, WEBM, media, upload

pytestmark = pytest.mark.django_db
KYC_KEY = base64.b64encode(b"k" * 32).decode()

DETAILS = {
    "legal_name": "Nadia Rahman", "date_of_birth": "1994-03-12", "country_code": "BD",
    "document_number": "BD-1234-567890", "consent": "on",
}


@pytest.fixture(autouse=True)
def kyc_key(settings):
    settings.KYC_DATA_KEY = KYC_KEY
    return settings


def submit(user, document_type="NATIONAL_ID", files=None):
    form = IdentityVerificationForm({**DETAILS, "document_type": document_type}, files if files is not None else media(document_type))
    assert form.is_valid(), form.errors
    with transaction.atomic():
        locked_verification(user)
        return submit_identity_verification(user=user, cleaned_data=form.cleaned_data, media_files=form.media_files, media_types=form.media_types)


@pytest.fixture
def user():
    return get_user_model().objects.create_user(email="kyc-media@example.com", password="Identity-pass-9", is_verified=True)


# Validation


def test_two_sided_documents_need_the_back():
    nid = IdentityVerificationForm({**DETAILS, "document_type": "NATIONAL_ID"}, media("PASSPORT"))
    passport = IdentityVerificationForm({**DETAILS, "document_type": "PASSPORT"}, media("PASSPORT"))
    assert not nid.is_valid() and "document_back" in nid.errors
    assert passport.is_valid(), passport.errors


@pytest.mark.parametrize(
    ("field", "data", "message"),
    [
        ("document_front", b"%PDF-1.7" + b"\x00" * 20000, "JPEG or PNG"),
        ("face_still", b"GIF89a" + b"\x00" * 20000, "JPEG or PNG"),
        ("face_video", b"ID3" + b"\x00" * 60000, "WebM, MP4 or MOV"),
        ("face_video", WEBM[:1000], "too small"),
        ("document_front", JPEG[:500], "too small"),
    ],
)
def test_files_are_checked_by_content_not_name(field, data, message):
    files = media("PASSPORT")
    files[field] = upload("looks-fine.jpg" if field != "face_video" else "video.webm", data, "image/jpeg")
    form = IdentityVerificationForm({**DETAILS, "document_type": "PASSPORT"}, files)
    assert not form.is_valid()
    assert message in " ".join(form.errors[field])


def test_size_limits(monkeypatch):
    monkeypatch.setattr(kyc_media, "IMAGE_MAX_BYTES", 15 * 1024)
    form = IdentityVerificationForm({**DETAILS, "document_type": "PASSPORT"}, media("PASSPORT"))
    assert not form.is_valid() and "MB or smaller" in " ".join(form.errors["document_front"])


def test_mp4_mov_and_png_are_accepted():
    files = media("PASSPORT")
    files["face_video"] = upload("face.mp4", MP4, "video/mp4")
    files["document_front"] = upload("front.png", PNG, "image/png")
    form = IdentityVerificationForm({**DETAILS, "document_type": "PASSPORT"}, files)
    assert form.is_valid(), form.errors
    assert form.media_types == {"DOCUMENT_FRONT": "image/png", "FACE_STILL": "image/jpeg", "FACE_VIDEO": "video/mp4"}


# Encryption


def test_files_are_encrypted_and_bound_to_their_record(user, settings):
    verification = submit(user)
    items = {item.kind: item for item in verification.media.all()}
    assert set(items) == {"DOCUMENT_FRONT", "DOCUMENT_BACK", "FACE_STILL", "FACE_VIDEO"}

    video = items["FACE_VIDEO"]
    stored = (settings.KYC_MEDIA_ROOT / video.storage_name).read_bytes()
    assert WEBM[:4096] not in stored and len(stored) == len(WEBM) + 12 + 16
    assert kyc_media.read(video) == WEBM
    assert video.content_type == "video/webm" and video.size == len(WEBM)

    # Copying one person's ciphertext onto another record fails authentication.
    front = items["DOCUMENT_FRONT"]
    shutil.copy(settings.KYC_MEDIA_ROOT / items["FACE_STILL"].storage_name, settings.KYC_MEDIA_ROOT / front.storage_name)
    with pytest.raises(InvalidTag):
        kyc_media.read(front)


def test_resubmission_replaces_earlier_files(user, settings):
    first = submit(user, "PASSPORT")
    old = list(first.media.all())
    first.status = IdentityVerification.Status.REJECTED
    first.rejection_reason = "Blurry photo"
    first.save()

    second = submit(user, "PASSPORT")

    for item in old:
        item.refresh_from_db()
        assert item.purged_at is not None and not (settings.KYC_MEDIA_ROOT / f"{item.pk.hex}.bin").exists()
    assert second.media.filter(purged_at__isnull=True).count() == 3


def test_account_deletion_removes_identity_files(user):
    verification = submit(user, "PASSPORT")
    deactivate_account(user=user)
    assert verification.media.filter(purged_at__isnull=True).count() == 0


# Retention


def review(verification, status, days_ago):
    verification.status = status
    verification.rejection_reason = "" if status == "APPROVED" else "Mismatch"
    verification.reviewed_at = timezone.now() - timedelta(days=days_ago)
    verification.save()


def test_files_are_deleted_30_days_after_the_decision(user, settings):
    verification = submit(user, "PASSPORT")
    review(verification, "APPROVED", 29)
    assert kyc_media.purge_expired() == 0

    review(verification, "APPROVED", 31)
    call_command("apply_retention")

    remaining = verification.media.all()
    assert all(item.purged_at for item in remaining)
    assert all(item.sha256 for item in remaining)
    assert not any(settings.KYC_MEDIA_ROOT.glob("*.bin"))


def test_pending_submissions_are_kept(user):
    verification = submit(user, "PASSPORT")
    IdentityVerification.objects.filter(pk=verification.pk).update(submitted_at=timezone.now() - timedelta(days=90))
    assert kyc_media.purge_expired() == 0


def test_orphaned_files_are_removed(settings):
    settings.KYC_MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
    orphan = settings.KYC_MEDIA_ROOT / "abc.bin"
    orphan.write_bytes(b"x")
    assert kyc_media.purge_orphans(min_age=timedelta(seconds=-1)) == 1
    assert not orphan.exists()


# Admin review


def test_reviewer_needs_document_permission_and_views_are_audited(client, user):
    verification = submit(user, "PASSPORT")
    video = verification.media.get(kind="FACE_VIDEO")
    url = reverse("admin:accounts_identityverification_media", args=[verification.pk, video.pk])
    staff = get_user_model().objects.create_user(email="reviewer@example.com", password="Review-pass-9", is_staff=True, is_verified=True)
    staff.user_permissions.add(Permission.objects.get(codename="view_identityverification"))
    client.force_login(staff)
    assert client.get(url).status_code == 403
    page = client.get(reverse("admin:accounts_identityverification_change", args=[verification.pk])).content.decode()
    assert url not in page

    staff.user_permissions.add(Permission.objects.get(codename="view_identity_document"))
    staff = get_user_model().objects.get(pk=staff.pk)
    client.force_login(staff)
    page = client.get(reverse("admin:accounts_identityverification_change", args=[verification.pk])).content.decode()
    response = client.get(url)

    assert url in page and "<video" in page
    assert response.status_code == 200 and response.content == WEBM
    assert response["Content-Type"] == "video/webm" and "no-store" in response["Cache-Control"]
    assert AuditEvent.objects.filter(actor=staff, action="kyc.media_viewed", metadata__kind="FACE_VIDEO").exists()

    kyc_media.purge(video)
    assert client.get(url).status_code == 404


# Automated checks


class FakeProvider(kyc_checks.IdentityCheckProvider):
    name = "fake"

    def check(self, *, verification, media):
        assert media["FACE_STILL"] == JPEG and media["DOCUMENT_FRONT"] == JPEG
        return kyc_checks.CheckResult(passed=True, score=Decimal("0.987"), reference="ref-1", details={"face_match": True})


def test_no_provider_means_manual_review(user):
    verification = submit(user, "PASSPORT")
    assert not IdentityCheck.objects.filter(verification=verification).exists()


def test_configured_provider_runs_after_submission(user, settings, django_capture_on_commit_callbacks):
    settings.KYC_CHECK_PROVIDER = "fake"
    with patch.dict(kyc_checks.PROVIDERS, {"fake": FakeProvider}), patch("apps.accounts.tasks.run_identity_check.apply_async") as queued:
        with django_capture_on_commit_callbacks(execute=True):
            verification = submit(user, "PASSPORT")
        check = IdentityCheck.objects.get(verification=verification)
        assert queued.call_args.kwargs["args"] == [check.pk]
        kyc_checks.run_check(check.pk)

    check.refresh_from_db()
    assert (check.status, check.score, check.reference) == ("PASSED", Decimal("0.987"), "ref-1")
    verification.refresh_from_db()
    assert verification.status == IdentityVerification.Status.PENDING  # an admin still decides


def test_provider_errors_are_recorded_not_raised(user, settings):
    class Broken(FakeProvider):
        def check(self, *, verification, media):
            raise TimeoutError("vendor down")

    settings.KYC_CHECK_PROVIDER = "fake"
    with patch.dict(kyc_checks.PROVIDERS, {"fake": Broken}), patch("apps.accounts.tasks.run_identity_check.apply_async"):
        verification = submit(user, "PASSPORT")
        check = kyc_checks.run_check(IdentityCheck.objects.get(verification=verification).pk)
    assert check.status == "ERROR" and check.details == {"error": "TimeoutError"}


# Web page


def test_kyc_page_allows_camera_and_blob_previews_only_there(client, user):
    client.force_login(user)
    kyc = client.get(reverse("accounts:kyc"))
    other = client.get(reverse("dashboard"))

    assert "camera=(self)" in kyc["Permissions-Policy"] and "microphone=()" in kyc["Permissions-Policy"]
    assert "media-src 'self' blob:" in kyc["Content-Security-Policy"]
    assert "camera=()" in other["Permissions-Policy"] and "blob:" not in other["Content-Security-Policy"]
    page = kyc.content.decode()
    assert 'enctype="multipart/form-data"' in page and "kyc-capture.js" in page
    assert 'name="face_video"' in page and 'capture="user"' in page and 'capture="environment"' in page


def test_web_submission_stores_media(client, user):
    client.force_login(user)
    response = client.post(reverse("accounts:kyc"), {**DETAILS, "document_type": "PASSPORT", **media("PASSPORT")})
    assert response.status_code == 302
    assert IdentityMedia.objects.filter(verification__user=user).count() == 3


def test_missing_video_is_reported_on_the_web_form(client, user):
    client.force_login(user)
    files = media("PASSPORT")
    files.pop("face_video")
    response = client.post(reverse("accounts:kyc"), {**DETAILS, "document_type": "PASSPORT", **files})
    assert response.status_code == 200
    assert "Capture this before submitting." in response.content.decode()
    assert not IdentityVerification.objects.filter(user=user).exists()


def test_validation_error_type():
    with pytest.raises(ValidationError):
        kyc_media.validate_media("PASSPORT", {})
