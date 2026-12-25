import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create or update the superuser configured in the environment."

    def handle(self, *args, **options):
        email = os.environ.get("DJANGO_SUPERUSER_EMAIL")
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD")
        if not email and not password:
            self.stdout.write("Superuser credentials not configured; skipping.")
            return
        if not email or not password:
            raise CommandError(
                "DJANGO_SUPERUSER_EMAIL and DJANGO_SUPERUSER_PASSWORD must both be set."
            )

        user, created = get_user_model().objects.get_or_create(email=email)
        user.is_staff = True
        user.is_superuser = True
        user.is_verified = True
        user.set_password(password)
        user.save()
        self.stdout.write(self.style.SUCCESS(f"Superuser {'created' if created else 'updated'}."))
