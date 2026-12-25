"""Encrypted KYC media: document photos, a face still and the guided face video.

Every file is checked by its leading bytes (not the name or the browser's claimed type),
encrypted with AES-GCM under KYC_DATA_KEY, and written under KYC_MEDIA_ROOT with a random
name. The additional authenticated data binds the ciphertext to its user, record and kind,
so a file cannot be swapped onto another person's verification.
"""

import hashlib
import os
from datetime import timedelta
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone

from .kyc import _key
from .models import IdentityMedia, IdentityVerification

Kind = IdentityMedia.Kind

IMAGE_MAX_BYTES = 8 * 1024 * 1024
IMAGE_MIN_BYTES = 10 * 1024
VIDEO_MAX_BYTES = 30 * 1024 * 1024
VIDEO_MIN_BYTES = 50 * 1024
RETENTION_DAYS = 30

# Document types that have information on both sides.
TWO_SIDED = {IdentityVerification.DocumentType.NATIONAL_ID, IdentityVerification.DocumentType.DRIVING_LICENCE}


def _sniff_image(head):
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    return None


def _sniff_video(head):
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm"
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        return "video/quicktime" if brand == b"qt  " else "video/mp4"
    return None


def detect(kind, upload):
    """Validate one uploaded file for `kind` and return its real content type."""
    is_video = kind == Kind.FACE_VIDEO
    label = "The face video" if is_video else ("The face photo" if kind == Kind.FACE_STILL else "The document photo")
    size = getattr(upload, "size", 0) or 0
    low, high = (VIDEO_MIN_BYTES, VIDEO_MAX_BYTES) if is_video else (IMAGE_MIN_BYTES, IMAGE_MAX_BYTES)
    if size < low:
        raise ValidationError(f"{label} is too small or empty. Capture it again.")
    if size > high:
        raise ValidationError(f"{label} must be {high // (1024 * 1024)} MB or smaller.")
    upload.seek(0)
    head = upload.read(16)
    upload.seek(0)
    content_type = _sniff_video(head) if is_video else _sniff_image(head)
    if content_type is None:
        expected = "a WebM, MP4 or MOV video" if is_video else "a JPEG or PNG photo"
        raise ValidationError(f"{label} must be {expected}.")
    return content_type


def required_kinds(document_type):
    kinds = [Kind.DOCUMENT_FRONT, Kind.FACE_STILL, Kind.FACE_VIDEO]
    if document_type in TWO_SIDED:
        kinds.insert(1, Kind.DOCUMENT_BACK)
    return kinds


def validate_media(document_type, files):
    """Check the set of uploads for a submission. Returns {kind: content_type} or raises {field: error}."""
    errors = {}
    types = {}
    for kind in required_kinds(document_type):
        upload = files.get(kind)
        field = kind.lower()
        if upload is None:
            errors[field] = "Capture the back of the document." if kind == Kind.DOCUMENT_BACK else f"{Kind(kind).label} is required."
            continue
        try:
            types[kind] = detect(kind, upload)
        except ValidationError as exc:
            errors[field] = exc.messages[0]
    if errors:
        raise ValidationError(errors)
    return types


def _root():
    return Path(getattr(settings, "KYC_MEDIA_ROOT", Path(settings.MEDIA_ROOT) / "kyc"))


def _aad(media):
    return f"{media.verification.user_id}:{media.pk}:{media.kind}".encode()


def store(*, verification, kind, upload, content_type):
    """Encrypt and save one upload. Call inside the submission transaction."""
    upload.seek(0)
    data = upload.read()
    media = IdentityMedia(
        verification=verification,
        kind=kind,
        content_type=content_type,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )
    media.storage_name = f"{media.pk.hex}.bin"
    nonce = os.urandom(12)
    ciphertext = AESGCM(_key()).encrypt(nonce, data, _aad(media))
    root = _root()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = root / media.storage_name
    with open(path, "xb") as handle:
        handle.write(nonce + ciphertext)
    os.chmod(path, 0o600)
    media.save()
    return media


def read(media):
    """Decrypt a stored file for an authorized reviewer. Raises FileNotFoundError once purged."""
    if media.purged_at or not media.storage_name:
        raise FileNotFoundError("This file was deleted under the retention policy.")
    blob = (_root() / media.storage_name).read_bytes()
    return AESGCM(_key()).decrypt(blob[:12], blob[12:], _aad(media))


def purge(media):
    if media.storage_name:
        try:
            (_root() / media.storage_name).unlink()
        except FileNotFoundError:
            pass
    media.storage_name = ""
    media.purged_at = timezone.now()
    media.save(update_fields=("storage_name", "purged_at"))


def purge_superseded(verification):
    """A resubmission replaces earlier files, which are deleted right away."""
    count = 0
    for media in verification.media.filter(purged_at__isnull=True):
        purge(media)
        count += 1
    return count


def purge_expired(now=None):
    """Delete files 30 days after an approval or rejection. Returns how many were deleted."""
    cutoff = (now or timezone.now()) - timedelta(days=RETENTION_DAYS)
    expired = IdentityMedia.objects.filter(
        purged_at__isnull=True,
        verification__status__in=(IdentityVerification.Status.APPROVED, IdentityVerification.Status.REJECTED),
        verification__reviewed_at__lte=cutoff,
    ).select_related("verification")
    count = 0
    for media in expired:
        purge(media)
        count += 1
    return count


def purge_orphans(min_age=timedelta(days=1)):
    """Remove encrypted files left by a submission whose transaction rolled back."""
    root = _root()
    if not root.exists():
        return 0
    live = set(IdentityMedia.objects.filter(purged_at__isnull=True).values_list("storage_name", flat=True))
    cutoff = (timezone.now() - min_age).timestamp()
    count = 0
    for path in root.glob("*.bin"):
        if path.name not in live and path.stat().st_mtime < cutoff:
            path.unlink(missing_ok=True)
            count += 1
    return count
