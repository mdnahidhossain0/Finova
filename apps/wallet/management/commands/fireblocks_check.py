"""Read-only check of the Fireblocks settings. It prints no secrets."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.wallet.fireblocks import FireblocksError, asset_id, get_client, is_configured


class Command(BaseCommand):
    help = "Confirm the treasury vault can read each configured USDT asset."

    def handle(self, *args, **options):
        try:
            client = get_client()
        except (FireblocksError, ValueError) as exc:
            raise CommandError(f"Fireblocks settings are incomplete or invalid: {exc}") from exc
        ready = 0
        for network in settings.FIREBLOCKS_ASSET_IDS:
            if not is_configured(network):
                self.stdout.write(f"{network}: no asset ID configured")
                continue
            try:
                wallet = client.vault_asset(settings.FIREBLOCKS_TREASURY_VAULT_ID, asset_id(network))
            except FireblocksError as exc:
                self.stdout.write(f"{network}: {asset_id(network)} failed: {exc}")
                continue
            ready += 1
            self.stdout.write(f"{network}: {asset_id(network)} available balance {wallet.get('available', 'unknown')}")
        if not ready:
            raise CommandError("No configured network passed the check.")
