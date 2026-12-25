import django.core.validators
import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [("wallet", "0002_wallet_reservations"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="MoneyRequest",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("amount_minor", models.BigIntegerField(validators=[django.core.validators.MinValueValidator(1)])),
                ("currency", models.CharField(choices=[("USD", "USD ($)"), ("BDT", "BDT (৳)"), ("CNY", "CNY (¥)")], max_length=3)),
                ("note", models.CharField(blank=True, max_length=240)),
                ("status", models.CharField(choices=[("PENDING", "Pending"), ("ACCEPTED", "Accepted"), ("DECLINED", "Declined"), ("CANCELLED", "Cancelled")], default="PENDING", max_length=20)),
                ("expires_at", models.DateTimeField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("responded_at", models.DateTimeField(blank=True, null=True)),
                ("payer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="received_money_requests", to=settings.AUTH_USER_MODEL)),
                ("requester", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="sent_money_requests", to=settings.AUTH_USER_MODEL)),
                ("transfer", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to="wallet.transfer")),
            ],
        )
    ]
