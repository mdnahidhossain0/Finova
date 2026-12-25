from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("wallet", "0003_walletaccount_permissions")]

    operations = [
        migrations.CreateModel(
            name="RiskAddress",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("network", models.CharField(choices=[("TON", "TON"), ("TRON", "TRON")], max_length=8)),
                ("address", models.CharField(max_length=128)),
                ("risk_level", models.CharField(choices=[("MEDIUM", "Medium"), ("HIGH", "High")], default="HIGH", max_length=10)),
                ("reason", models.CharField(max_length=240)),
                ("source", models.CharField(blank=True, max_length=160)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ("network", "address")},
        ),
        migrations.AddConstraint(
            model_name="riskaddress",
            constraint=models.UniqueConstraint(fields=("network", "address"), name="risk_address_network_unique"),
        ),
    ]
