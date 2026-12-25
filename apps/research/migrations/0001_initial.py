import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="ResearchSource",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("url", models.URLField(max_length=1000)),
                ("title", models.CharField(max_length=300)),
                ("snippet", models.TextField(blank=True, max_length=4000)),
                ("evidence", models.TextField(blank=True, max_length=12000)),
                ("status", models.CharField(choices=[("DISCOVERED", "Discovered"), ("FETCHED", "Fetched"), ("VERIFIED", "Verified"), ("UNAVAILABLE", "Unavailable")], default="DISCOVERED", max_length=20)),
                ("observed_at", models.DateTimeField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="research_sources", to=settings.AUTH_USER_MODEL)),
            ],
        ),
    ]
