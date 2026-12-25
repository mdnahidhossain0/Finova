from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.shopping.models import CatalogItem


ITEMS = (
    ("USD-LAPTOP-STAND", "US Partner Store", "Laptop stand", "Silver", 4999, "USD"),
    ("BDT-KEYBOARD", "Dhaka Partner Store", "Mechanical keyboard", "US layout", 6999, "USD"),
    ("CNY-MOUSE", "China Partner Store", "Wireless mouse", "Black", 2799, "USD"),
)


class Command(BaseCommand):
    help = "Seed the local partner product catalog."

    def handle(self, *args, **options):
        observed_at = timezone.now()
        for sku, seller, title, variant, price_minor, currency in ITEMS:
            CatalogItem.objects.update_or_create(
                sku=sku,
                defaults={"seller": seller, "title": title, "variant": variant, "price_minor": price_minor, "currency": currency, "in_stock": True, "observed_at": observed_at},
            )
        self.stdout.write(self.style.SUCCESS(f"Seeded {len(ITEMS)} catalog items."))
