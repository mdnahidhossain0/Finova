from django.contrib import admin
from security.admin import ReadOnlyRecordAdmin

from .models import MoneyRequest


@admin.register(MoneyRequest)
class MoneyRequestAdmin(ReadOnlyRecordAdmin):
    list_display = ("id", "requester", "payer", "amount_minor", "currency", "status", "expires_at", "created_at")
    list_filter = ("status", "currency")
    search_fields = ("requester__email", "payer__email", "note")
    ordering = ("-created_at",)
