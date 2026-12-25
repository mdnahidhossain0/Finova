import uuid

from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone


def generate_transfer_key():
    return f"AW-{uuid.uuid4().hex[:16].upper()}"


class UserManager(BaseUserManager):
    """Manager for custom email-based User model."""

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("The Email field must be set")
        email = self.normalize_email(email.strip()).lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self.create_user(email, password, **extra_fields)

    def get_by_natural_key(self, username):
        return self.get(email__iexact=username.strip())


class User(AbstractUser):
    """Custom User model with email as unique identifier."""

    username = None
    email = models.EmailField("email address", unique=True)
    is_verified = models.BooleanField(default=False)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    class Meta(AbstractUser.Meta):
        constraints = [models.UniqueConstraint(Lower("email"), name="user_email_casefold_unique")]

    def clean(self):
        super().clean()
        self.email = self.email.strip().lower()

    def __str__(self):
        return self.email

    @property
    def public_name(self):
        try:
            return self.profile.display_name or "Finova user"
        except Profile.DoesNotExist:
            return "Finova user"

    @property
    def transfer_key(self):
        try:
            return self.profile.transfer_key
        except Profile.DoesNotExist:
            return ""

    @property
    def has_approved_kyc(self):
        if self.is_staff:
            return True
        try:
            return self.identity_verification.status == IdentityVerification.Status.APPROVED
        except IdentityVerification.DoesNotExist:
            return False

    @property
    def is_kyc_approved(self):
        return not settings.KYC_ENFORCEMENT_ENABLED or self.has_approved_kyc


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, related_name="profile", on_delete=models.CASCADE)
    display_name = models.CharField(max_length=80, blank=True)
    transfer_key = models.CharField(max_length=35, unique=True, default=generate_transfer_key, editable=False)
    # ISO 3166 alpha-2. Amounts stay in USD/USDT; the country only picks the currency for
    # "about X locally" estimates (see apps/fx).
    country = models.CharField(max_length=2, blank=True)
    timezone = models.CharField(max_length=64, default="UTC")

    def __str__(self):
        return self.display_name or "Finova user"

    @property
    def country_name(self):
        from apps.fx.services import country_name

        return country_name(self.country)


class IdentityVerification(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending review"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    class DocumentType(models.TextChoices):
        PASSPORT = "PASSPORT", "Passport"
        NATIONAL_ID = "NATIONAL_ID", "National identity card"
        DRIVING_LICENCE = "DRIVING_LICENCE", "Driving licence"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, related_name="identity_verification", on_delete=models.PROTECT)
    legal_name = models.CharField(max_length=120)
    date_of_birth = models.DateField()
    country_code = models.CharField(max_length=2)
    document_type = models.CharField(max_length=20, choices=DocumentType.choices)
    document_number_ciphertext = models.BinaryField()
    document_number_nonce = models.BinaryField()
    document_number_last4 = models.CharField(max_length=4)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    rejection_reason = models.CharField(max_length=500, blank=True)
    submitted_at = models.DateTimeField(default=timezone.now)
    consented_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="reviewed_identity_verifications",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
    )

    class Meta:
        ordering = ("-submitted_at",)
        permissions = [("view_identity_document", "Can view decrypted identity document numbers")]
        constraints = [
            models.CheckConstraint(condition=models.Q(status__in=("PENDING", "APPROVED", "REJECTED")), name="kyc_status_valid"),
            models.CheckConstraint(
                condition=~models.Q(status="REJECTED") | ~models.Q(rejection_reason=""),
                name="kyc_rejection_reason_required",
            ),
        ]

    def __str__(self):
        return f"{self.user.public_name} · {self.get_status_display()}"

    def clean(self):
        if self.status == self.Status.REJECTED and not self.rejection_reason.strip():
            raise ValidationError({"rejection_reason": "Explain what the user must correct before resubmitting."})


class IdentityMedia(models.Model):
    """One encrypted KYC file: a document photo, a face still or the guided face video.

    The bytes on disk are AES-GCM ciphertext (see apps/accounts/kyc_media.py). Files are
    deleted 30 days after the review decision; this row, its hash and the audit trail stay.
    """

    class Kind(models.TextChoices):
        DOCUMENT_FRONT = "DOCUMENT_FRONT", "Document front"
        DOCUMENT_BACK = "DOCUMENT_BACK", "Document back"
        FACE_STILL = "FACE_STILL", "Face photo"
        FACE_VIDEO = "FACE_VIDEO", "Face video (front, left, right)"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    verification = models.ForeignKey(IdentityVerification, related_name="media", on_delete=models.CASCADE)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    content_type = models.CharField(max_length=40)
    size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    storage_name = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    purged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("created_at",)
        indexes = [models.Index(fields=("verification", "kind"), name="identity_media_kind_idx")]

    def __str__(self):
        return f"{self.get_kind_display()} · {self.verification_id}"


class IdentityCheck(models.Model):
    """Result of an automated identity check (face match, liveness) from a pluggable provider."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PASSED = "PASSED", "Passed"
        FAILED = "FAILED", "Failed"
        ERROR = "ERROR", "Provider error"

    verification = models.ForeignKey(IdentityVerification, related_name="checks", on_delete=models.CASCADE)
    provider = models.CharField(max_length=40)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    score = models.DecimalField(max_digits=6, decimal_places=3, null=True, blank=True)
    reference = models.CharField(max_length=120, blank=True)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.provider} · {self.get_status_display()}"
