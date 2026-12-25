import django.core.validators
import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="CatalogItem", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("sku", models.CharField(max_length=60, unique=True)), ("seller", models.CharField(max_length=120)),
            ("title", models.CharField(max_length=180)), ("variant", models.CharField(blank=True, max_length=120)),
            ("price_minor", models.BigIntegerField(validators=[django.core.validators.MinValueValidator(1)])),
            ("currency", models.CharField(choices=[("USD", "USD ($)"), ("BDT", "BDT (৳)"), ("CNY", "CNY (¥)")], max_length=3)),
            ("in_stock", models.BooleanField(default=True)), ("observed_at", models.DateTimeField()),
        ]),
        migrations.CreateModel(name="Proposal", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ("snapshot", models.JSONField()), ("fingerprint", models.CharField(max_length=64)),
            ("status", models.CharField(choices=[("PENDING", "Pending"), ("APPROVED", "Approved"), ("CONSUMED", "Consumed")], default="PENDING", max_length=20)),
            ("expires_at", models.DateTimeField()), ("approved_at", models.DateTimeField(blank=True, null=True)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.CreateModel(name="MockOrder", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ("confirmation", models.CharField(max_length=80, unique=True)), ("created_at", models.DateTimeField(auto_now_add=True)),
            ("proposal", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, to="shopping.proposal")),
        ]),
    ]
