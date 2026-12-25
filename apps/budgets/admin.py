from django.contrib import admin

from .models import BudgetEstimate, ProjectPlan


@admin.register(BudgetEstimate)
class BudgetEstimateAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "owner",
        "version",
        "currency",
        "typical_estimate_minor",
        "confidence",
        "created_at",
    )
    list_filter = ("currency", "confidence")
    search_fields = ("title", "owner__email", "scope_summary")
    ordering = ("-created_at",)


@admin.register(ProjectPlan)
class ProjectPlanAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "created_at")
    search_fields = ("title", "owner__email", "summary")
    ordering = ("-created_at",)
