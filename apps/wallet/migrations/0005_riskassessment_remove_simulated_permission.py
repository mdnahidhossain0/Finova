import django.core.validators
import django.db.models.deletion
import uuid
from decimal import Decimal

from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("wallet", "0004_riskaddress"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="walletaccount",
            options={},
        ),
        migrations.CreateModel(
            name="RiskAssessment",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("network", models.CharField(choices=[("TON", "TON"), ("TRON", "TRON")], max_length=8)),
                ("destination_fingerprint", models.CharField(max_length=64)),
                ("destination_hint", models.CharField(max_length=24)),
                ("amount", models.DecimalField(decimal_places=6, max_digits=18, validators=[django.core.validators.MinValueValidator(Decimal("0.000001"))])),
                ("status", models.CharField(choices=[("PASS", "Local checks passed"), ("REVIEW", "Manual review"), ("BLOCKED", "Blocked")], max_length=10)),
                ("findings", models.JSONField(default=list)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="risk_assessments", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("-created_at",)},
        ),
        migrations.AddIndex(
            model_name="riskassessment",
            index=models.Index(fields=["owner", "-created_at"], name="risk_owner_created_idx"),
        ),
    ]
