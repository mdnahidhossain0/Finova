from django.contrib import admin

from .models import ExchangeRate


@admin.register(ExchangeRate)
class ExchangeRateAdmin(admin.ModelAdmin):
    list_display = ("currency", "per_usd", "provider_updated_at", "fetched_at")
    search_fields = ("currency",)
    readonly_fields = ("currency", "per_usd", "provider_updated_at", "fetched_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
