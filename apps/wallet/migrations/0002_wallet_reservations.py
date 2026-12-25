import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("wallet", "0001_initial")]
    operations = [
        migrations.AddField(
            model_name="walletaccount",
            name="reserved_minor",
            field=models.BigIntegerField(default=0, validators=[django.core.validators.MinValueValidator(0)]),
        ),
        migrations.AddConstraint(
            model_name="walletaccount",
            constraint=models.CheckConstraint(condition=models.Q(("reserved_minor__gte", 0)), name="wallet_reserved_nonnegative"),
        ),
        migrations.AddConstraint(
            model_name="walletaccount",
            constraint=models.CheckConstraint(condition=models.Q(("balance_minor__gte", models.F("reserved_minor"))), name="wallet_reserve_within_balance"),
        ),
    ]

