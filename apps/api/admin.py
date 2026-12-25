from django.contrib import admin

from .models import MobileSession


@admin.register(MobileSession)
class MobileSessionAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "platform", "device_name", "created_at", "last_used_at", "revoked_at", "revoke_reason")
    list_filter = ("platform", "revoke_reason")
    search_fields = ("id", "device_name")
    # Token digests and the password binding are never shown.
    fields = readonly_fields = (
        "id", "user", "platform", "device_name", "created_at", "last_used_at",
        "access_expires_at", "refresh_expires_at", "expires_at", "revoked_at", "revoke_reason",
    )

    def has_add_permission(self, request):
        return False
