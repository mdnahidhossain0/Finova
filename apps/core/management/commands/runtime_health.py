from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils.crypto import get_random_string


class Command(BaseCommand):
    help = "Probe database and shared cache connectivity without making an HTTP request."

    def handle(self, *args, **options):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            key = "health:" + get_random_string(16)
            cache.set(key, "ok", timeout=10)
            if cache.get(key) != "ok":
                raise RuntimeError("Cache unavailable")
            cache.delete(key)
        except Exception as exc:
            raise CommandError("Database or shared cache health probe failed.") from exc
        self.stdout.write("Database and cache healthy.")
