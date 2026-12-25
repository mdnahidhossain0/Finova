from django.contrib import admin

from .models import AuditEvent, OperationalRun


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    list_display = ("action", "actor", "object_type", "object_id", "outcome", "reason_code", "created_at")
    list_filter = ("outcome", "object_type")
    search_fields = ("action", "reason_code", "actor__email", "object_id")
    ordering = ("-created_at",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(OperationalRun)
class OperationalRunAdmin(admin.ModelAdmin):
    list_display = ("kind", "status", "started_by", "created_at")
    list_filter = ("status", "kind")
    ordering = ("-created_at",)
