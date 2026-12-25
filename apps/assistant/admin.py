from django.contrib import admin

from .models import Conversation, Message, PartnerApp


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "intent", "status", "created_at", "updated_at", "deleted_at")
    list_filter = ("intent", "status", "deleted_at")
    search_fields = ("title", "owner__email")
    ordering = ("-updated_at",)


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("conversation", "role", "created_at", "deleted_at")
    list_filter = ("role", "deleted_at")
    search_fields = ("content",)
    ordering = ("created_at",)


@admin.register(PartnerApp)
class PartnerAppAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "catalog_seller", "status", "purchase_enabled", "updated_at")
    list_filter = ("status", "purchase_enabled", "category")
    search_fields = ("name", "description", "catalog_seller")
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("name",)
