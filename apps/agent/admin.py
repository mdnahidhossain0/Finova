from django.contrib import admin

from .models import ApprovalRequest, CommerceTask, TaskLog, TaskStep


class TaskStepInline(admin.TabularInline):
    model = TaskStep
    extra = 0
    fields = ("position", "agent", "title", "status", "requires_approval")
    readonly_fields = fields
    can_delete = False


@admin.register(CommerceTask)
class CommerceTaskAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "status", "planner", "created_at")
    list_filter = ("status", "planner")
    search_fields = ("title", "owner__email")
    readonly_fields = ("owner", "conversation", "request", "title", "status", "planner", "plan", "result", "created_at", "completed_at")
    inlines = (TaskStepInline,)

    def has_add_permission(self, request):
        return False


@admin.register(ApprovalRequest)
class ApprovalRequestAdmin(admin.ModelAdmin):
    list_display = ("action", "owner", "status", "created_at", "decided_at")
    list_filter = ("action", "status")
    readonly_fields = ("task", "step", "owner", "action", "connection", "snapshot", "fingerprint", "status", "result", "expires_at", "decided_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(TaskLog)
class TaskLogAdmin(admin.ModelAdmin):
    list_display = ("task", "agent", "level", "message", "created_at")
    list_filter = ("level", "agent")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
