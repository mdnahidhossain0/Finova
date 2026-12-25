from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html, format_html_join

from apps.audit.services import record_event

from .kyc import decrypt_document_number
from .kyc_media import read as read_media
from .models import IdentityCheck, IdentityMedia, IdentityVerification, Profile, User


@admin.register(User)
class AgentWalletUserAdmin(UserAdmin):
    ordering = ("email",)
    list_display = ("email", "is_verified", "is_staff", "is_active")
    search_fields = ("email",)
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Access", {"fields": ("is_active", "is_verified", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "password1", "password2", "is_staff", "is_verified")}),)
    filter_horizontal = ("groups", "user_permissions")


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "display_name", "transfer_key", "country", "timezone")
    search_fields = ("user__email", "display_name", "transfer_key")
    readonly_fields = ("transfer_key",)


@admin.register(IdentityVerification)
class IdentityVerificationAdmin(admin.ModelAdmin):
    list_display = ("user", "legal_name", "country_code", "document_type", "masked_document", "status", "submitted_at", "reviewed_by")
    list_filter = ("status", "country_code", "document_type")
    search_fields = ("user__email", "legal_name", "document_number_last4")
    readonly_fields = (
        "user",
        "legal_name",
        "date_of_birth",
        "country_code",
        "document_type",
        "decrypted_document_number",
        "identity_media",
        "automated_checks",
        "submitted_at",
        "consented_at",
        "updated_at",
        "reviewed_at",
        "reviewed_by",
    )
    fields = readonly_fields + ("status", "rejection_reason")
    actions = ("approve_selected", "reject_selected")

    def get_fields(self, request, obj=None):
        fields = super().get_fields(request, obj)
        if not request.user.has_perm("accounts.view_identity_document"):
            return [field for field in fields if field not in ("decrypted_document_number", "identity_media")]
        return fields

    def get_urls(self):
        return [
            path("<path:object_id>/media/<uuid:media_id>/", self.admin_site.admin_view(self.media_view), name="accounts_identityverification_media"),
            *super().get_urls(),
        ]

    def media_view(self, request, object_id, media_id):
        """Decrypt one KYC file for a reviewer with the document permission. Every view is audited."""
        if not request.user.has_perm("accounts.view_identity_document"):
            raise PermissionDenied
        media = get_object_or_404(IdentityMedia.objects.select_related("verification"), pk=media_id, verification_id=object_id)
        try:
            data = read_media(media)
        except FileNotFoundError as exc:
            raise Http404("This file was deleted under the retention policy.") from exc
        record_event(actor=request.user, action="kyc.media_viewed", obj=media.verification, outcome="SUCCESS", metadata={"kind": media.kind})
        response = HttpResponse(data, content_type=media.content_type)
        response["Content-Disposition"] = "inline"
        response["Cache-Control"] = "no-store"
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; media-src 'self'; sandbox"
        return response

    @admin.display(description="Photos and face video")
    def identity_media(self, obj):
        items = list(obj.media.all())
        if not items:
            return "No files (submitted before photo and video capture was required)."
        rows = []
        for item in items:
            if item.purged_at:
                rows.append((item.get_kind_display(), format_html("<em>Deleted {} (retention policy)</em>", item.purged_at.date())))
                continue
            url = reverse("admin:accounts_identityverification_media", args=[obj.pk, item.pk])
            if item.kind == IdentityMedia.Kind.FACE_VIDEO:
                preview = format_html('<video src="{}" controls preload="metadata" style="max-width:360px;display:block"></video>', url)
            else:
                preview = format_html('<a href="{}" target="_blank" rel="noopener"><img src="{}" alt="" style="max-width:360px;display:block"></a>', url, url)
            rows.append((item.get_kind_display(), preview))
        return format_html_join("", '<div style="margin-bottom:12px"><strong>{}</strong>{}</div>', rows)

    @admin.display(description="Automated checks")
    def automated_checks(self, obj):
        checks = list(obj.checks.all()[:5])
        if not checks:
            return "No automated provider configured; review the photos and video manually."
        return format_html_join(
            "", "<div>{} · {}{}</div>",
            ((check.provider, check.get_status_display(), f" · score {check.score}" if check.score is not None else "") for check in checks),
        )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def change_view(self, request, object_id, form_url="", extra_context=None):
        if request.method == "GET" and request.user.has_perm("accounts.view_identity_document"):
            obj = self.get_object(request, object_id)
            if obj and self.has_view_permission(request, obj):
                record_event(actor=request.user, action="kyc.document_viewed", obj=obj, outcome="SUCCESS")
        return super().change_view(request, object_id, form_url, extra_context)

    @admin.display(description="Document")
    def masked_document(self, obj):
        return f"••••{obj.document_number_last4}"

    @admin.display(description="Document number")
    def decrypted_document_number(self, obj):
        return decrypt_document_number(obj)

    def save_model(self, request, obj, form, change):
        if change and "status" in form.changed_data:
            obj.reviewed_at = timezone.now()
            obj.reviewed_by = request.user
            if obj.status == IdentityVerification.Status.APPROVED:
                obj.rejection_reason = ""
        super().save_model(request, obj, form, change)
        if change and "status" in form.changed_data:
            record_event(actor=request.user, action="kyc.reviewed", obj=obj, outcome=obj.status)

    @admin.action(description="Approve selected identity checks", permissions=["change"])
    def approve_selected(self, request, queryset):
        count = 0
        for verification in queryset.exclude(status=IdentityVerification.Status.APPROVED):
            verification.status = IdentityVerification.Status.APPROVED
            verification.rejection_reason = ""
            verification.reviewed_at = timezone.now()
            verification.reviewed_by = request.user
            verification.save(update_fields=("status", "rejection_reason", "reviewed_at", "reviewed_by", "updated_at"))
            record_event(actor=request.user, action="kyc.reviewed", obj=verification, outcome="APPROVED")
            count += 1
        self.message_user(request, f"Approved {count} identity check(s).", messages.SUCCESS)

    @admin.action(description="Reject selected identity checks for resubmission", permissions=["change"])
    def reject_selected(self, request, queryset):
        count = 0
        for verification in queryset.exclude(status=IdentityVerification.Status.REJECTED):
            verification.status = IdentityVerification.Status.REJECTED
            verification.rejection_reason = "Identity details could not be verified. Review every field and submit again."
            verification.reviewed_at = timezone.now()
            verification.reviewed_by = request.user
            verification.save(update_fields=("status", "rejection_reason", "reviewed_at", "reviewed_by", "updated_at"))
            record_event(actor=request.user, action="kyc.reviewed", obj=verification, outcome="REJECTED")
            count += 1
        self.message_user(request, f"Rejected {count} identity check(s).", messages.WARNING)


@admin.register(IdentityCheck)
class IdentityCheckAdmin(admin.ModelAdmin):
    list_display = ("verification", "provider", "status", "score", "created_at", "completed_at")
    list_filter = ("provider", "status")
    readonly_fields = ("verification", "provider", "status", "score", "reference", "details", "created_at", "completed_at")

    def has_add_permission(self, request):
        return False
