from django.core.management.base import BaseCommand, CommandError

from apps.fx.services import FxUnavailable, refresh_rates


class Command(BaseCommand):
    help = "Fetch the latest USD exchange rates from ExchangeRate-API. Safe to run from cron once a day."

    def handle(self, *args, **options):
        try:
            count = refresh_rates()
        except FxUnavailable as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"Stored rates for {count} currencies."))
