from django.contrib import admin

from .models import Connection


@admin.register(Connection)
class ConnectionAdmin(admin.ModelAdmin):
    """Read-only view. Token ciphertext is never shown."""

    list_display = ("owner", "provider", "status", "connected_at", "last_used_at", "revoked_at")
    list_filter = ("provider", "status")
    search_fields = ("owner__email", "provider")
    fields = ("owner", "provider", "status", "account_label", "scopes", "granted_capabilities", "key_version",
              "token_expires_at", "connected_at", "last_used_at", "revoked_at")
    readonly_fields = fields

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
