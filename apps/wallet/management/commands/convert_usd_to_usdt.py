"""Convert available USD wallet balances into USDT at 1:1 through the ledger."""

from django.core.management.base import BaseCommand
from django.db.models import F

from apps.wallet.models import Currency, WalletAccount
from apps.wallet.services import convert_usd_to_usdt


class Command(BaseCommand):
    help = "Report USD that can convert to USDT at 1:1. Nothing changes unless --apply is passed."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Post the conversion ledger entries.")

    def handle(self, *args, **options):
        accounts = (
            WalletAccount.objects.filter(currency=Currency.USD, is_active=True, balance_minor__gt=F("reserved_minor"))
            .select_related("owner")
            .order_by("pk")
        )
        wallets = 0
        total_minor = 0
        for account in accounts:
            amount_minor = (
                convert_usd_to_usdt(owner=account.owner)
                if options["apply"]
                else account.balance_minor - account.reserved_minor
            )
            wallets += 1 if amount_minor else 0
            total_minor += amount_minor
        verb = "Converted" if options["apply"] else "Would convert"
        amount = f"{total_minor // 100:,}.{total_minor % 100:02d}"
        self.stdout.write(self.style.SUCCESS(f"{verb} {amount} USD to USDT across {wallets} wallet(s)."))
