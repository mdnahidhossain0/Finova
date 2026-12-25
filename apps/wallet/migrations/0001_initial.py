import uuid

import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="LedgerTransaction",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("transaction_type", models.CharField(max_length=30)),
                ("status", models.CharField(choices=[("POSTED", "Posted"), ("REVERSED", "Reversed"), ("RECONCILIATION_REQUIRED", "Reconciliation Required")], default="POSTED", max_length=30)),
                ("idempotency_key", models.CharField(max_length=120, unique=True)),
                ("reference", models.CharField(blank=True, max_length=120)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("posted_at", models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.CreateModel(
            name="WalletAccount",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("currency", models.CharField(choices=[("USD", "USD ($)"), ("BDT", "BDT (৳)"), ("CNY", "CNY (¥)")], max_length=3)),
                ("balance_minor", models.BigIntegerField(default=0, validators=[django.core.validators.MinValueValidator(0)])),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name="LedgerEntry",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("direction", models.CharField(choices=[("DEBIT", "Debit"), ("CREDIT", "Credit")], max_length=6)),
                ("amount_minor", models.BigIntegerField(validators=[django.core.validators.MinValueValidator(1)])),
                ("currency", models.CharField(choices=[("USD", "USD ($)"), ("BDT", "BDT (৳)"), ("CNY", "CNY (¥)")], max_length=3)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="entries", to="wallet.walletaccount")),
                ("transaction", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="entries", to="wallet.ledgertransaction")),
            ],
        ),
        migrations.CreateModel(
            name="Transfer",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("amount_minor", models.BigIntegerField(validators=[django.core.validators.MinValueValidator(1)])),
                ("currency", models.CharField(choices=[("USD", "USD ($)"), ("BDT", "BDT (৳)"), ("CNY", "CNY (¥)")], max_length=3)),
                ("status", models.CharField(choices=[("POSTED", "Posted"), ("REJECTED", "Rejected")], default="POSTED", max_length=20)),
                ("idempotency_key", models.CharField(max_length=120, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("ledger_transaction", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, to="wallet.ledgertransaction")),
                ("recipient", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="received_transfers", to=settings.AUTH_USER_MODEL)),
                ("sender", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="sent_transfers", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.AddConstraint(
            model_name="walletaccount",
            constraint=models.UniqueConstraint(fields=("owner", "currency"), name="wallet_owner_currency_unique"),
        ),
        migrations.AddConstraint(
            model_name="walletaccount",
            constraint=models.CheckConstraint(condition=models.Q(("balance_minor__gte", 0)), name="wallet_balance_nonnegative"),
        ),
        migrations.AddConstraint(
            model_name="ledgerentry",
            constraint=models.CheckConstraint(condition=models.Q(("amount_minor__gt", 0)), name="entry_amount_positive"),
        ),
    ]
