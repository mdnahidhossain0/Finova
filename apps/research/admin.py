from django.contrib import admin

from .models import ResearchSource


@admin.register(ResearchSource)
class ResearchSourceAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "url", "status", "observed_at", "created_at")
    list_filter = ("status",)
    search_fields = ("title", "url", "owner__email")
    ordering = ("-observed_at",)
