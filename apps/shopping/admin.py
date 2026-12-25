from django.contrib import admin
from security.admin import ReadOnlyRecordAdmin

from .models import CatalogItem, Proposal


@admin.register(CatalogItem)
class CatalogItemAdmin(admin.ModelAdmin):
    list_display = ("sku", "title", "seller", "price_minor", "currency", "in_stock", "observed_at")
    list_filter = ("currency", "in_stock")
    search_fields = ("sku", "title", "seller")
    ordering = ("title",)


@admin.register(Proposal)
class ProposalAdmin(ReadOnlyRecordAdmin):
    list_display = ("id", "owner", "fingerprint", "status", "expires_at", "created_at")
    list_filter = ("status",)
    search_fields = ("owner__email", "fingerprint")
    ordering = ("-created_at",)

