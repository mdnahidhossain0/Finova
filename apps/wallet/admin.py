from django.contrib import admin

from .models import (
    ChainDeposit,
    ChainWithdrawal,
    LedgerEntry,
    LedgerTransaction,
    RiskAddress,
    RiskAssessment,
    Transfer,
    WalletAccount,
)


class FinancialRecordAdmin(admin.ModelAdmin):
    """Ledger history is posted by services; operators can only inspect it."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(WalletAccount)
class WalletAccountAdmin(admin.ModelAdmin):
    readonly_fields = ("owner", "currency", "balance_minor", "reserved_minor", "created_at")
    list_display = ("owner", "currency", "balance_minor", "reserved_minor", "is_active", "created_at")
    list_filter = ("currency", "is_active")
    search_fields = ("owner__email",)
    ordering = ("owner", "currency")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LedgerTransaction)
class LedgerTransactionAdmin(FinancialRecordAdmin):
    list_display = ("id", "transaction_type", "status", "idempotency_key", "created_at")
    list_filter = ("transaction_type", "status")
    search_fields = ("idempotency_key", "reference")
    ordering = ("-created_at",)


@admin.register(LedgerEntry)
class LedgerEntryAdmin(FinancialRecordAdmin):
    list_display = ("transaction", "account", "direction", "amount_minor", "currency", "created_at")
    list_filter = ("direction", "currency")
    ordering = ("-created_at",)


@admin.register(Transfer)
class TransferAdmin(FinancialRecordAdmin):
    list_display = ("id", "sender", "recipient", "amount_minor", "currency", "status", "created_at")
    list_filter = ("status", "currency")
    search_fields = ("sender__email", "recipient__email", "idempotency_key")
    ordering = ("-created_at",)


@admin.register(ChainWithdrawal)
class ChainWithdrawalAdmin(FinancialRecordAdmin):
    list_display = ("id", "owner", "network", "amount_minor", "fee_minor", "status", "failure_reason", "created_at")
    list_filter = ("status", "network")
    search_fields = ("owner__email", "provider_tx_id", "tx_hash")
    ordering = ("-created_at",)


@admin.register(ChainDeposit)
class ChainDepositAdmin(FinancialRecordAdmin):
    list_display = ("id", "owner", "network", "amount", "credited_minor", "status", "failure_reason", "created_at")
    list_filter = ("status", "network")
    search_fields = ("owner__email", "provider_tx_id", "tx_hash")
    ordering = ("-created_at",)


@admin.register(RiskAddress)
class RiskAddressAdmin(admin.ModelAdmin):
    list_display = ("network", "masked_address", "risk_level", "reason", "source", "is_active", "updated_at")
    list_filter = ("network", "risk_level", "is_active")
    search_fields = ("address", "reason", "source")
    ordering = ("network", "address")

    @admin.display(description="Address")
    def masked_address(self, obj):
        return f"{obj.address[:8]}…{obj.address[-6:]}"


@admin.register(RiskAssessment)
class RiskAssessmentAdmin(FinancialRecordAdmin):
    list_display = ("created_at", "owner", "network", "purpose", "destination_hint", "amount", "status")
    list_filter = ("network", "purpose", "status")
    search_fields = ("owner__email", "destination_fingerprint")
    readonly_fields = ("owner", "network", "purpose", "destination_fingerprint", "destination_hint", "amount", "status", "findings", "created_at")
    ordering = ("-created_at",)
