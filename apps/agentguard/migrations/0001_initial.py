import uuid

import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [("wallet", "0002_wallet_reservations"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="AgentTask", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ("title", models.CharField(max_length=160)),
            ("status", models.CharField(choices=[("DRAFT", "Draft"), ("READY", "Ready"), ("RUNNING", "Running"), ("SUBMITTED", "Submitted"), ("VERIFIED", "Verified"), ("FAILED", "Failed"), ("COMPLETED", "Completed"), ("DISPUTED", "Disputed")], default="DRAFT", max_length=20)),
            ("deadline", models.DateTimeField()), ("created_at", models.DateTimeField(auto_now_add=True)),
            ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="owned_tasks", to=settings.AUTH_USER_MODEL)),
            ("worker", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="assigned_tasks", to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.CreateModel(name="TaskPolicyVersion", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("version", models.PositiveIntegerField()),
            ("max_spend_minor", models.BigIntegerField(validators=[django.core.validators.MinValueValidator(0)])),
            ("currency", models.CharField(choices=[("USD", "USD ($)"), ("BDT", "BDT (৳)"), ("CNY", "CNY (¥)")], max_length=3)),
            ("allowed_tools", models.JSONField(default=list)), ("allowed_actions", models.JSONField(default=list)),
            ("allowed_recipient_ids", models.JSONField(default=list)), ("is_active", models.BooleanField(default=True)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("task", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="policies", to="agentguard.agenttask")),
        ]),
        migrations.CreateModel(name="ActionIntent", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ("action_type", models.CharField(max_length=60)), ("tool", models.CharField(max_length=80)),
            ("amount_minor", models.BigIntegerField(default=0, validators=[django.core.validators.MinValueValidator(0)])),
            ("currency", models.CharField(choices=[("USD", "USD ($)"), ("BDT", "BDT (৳)"), ("CNY", "CNY (¥)")], max_length=3)),
            ("parameters", models.JSONField(default=dict)), ("idempotency_key", models.CharField(max_length=120, unique=True)),
            ("status", models.CharField(choices=[("PROPOSED", "Proposed"), ("ALLOWED", "Allowed"), ("DENIED", "Denied"), ("CONSUMED", "Consumed")], default="PROPOSED", max_length=20)),
            ("reason_code", models.CharField(blank=True, max_length=80)), ("created_at", models.DateTimeField(auto_now_add=True)),
            ("policy", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="agentguard.taskpolicyversion")),
            ("recipient", models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ("task", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="intents", to="agentguard.agenttask")),
        ]),
        migrations.CreateModel(name="BudgetReservation", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("amount_minor", models.BigIntegerField(validators=[django.core.validators.MinValueValidator(0)])),
            ("status", models.CharField(choices=[("ACTIVE", "Active"), ("CONSUMED", "Consumed"), ("RELEASED", "Released")], default="ACTIVE", max_length=20)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("intent", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, to="agentguard.actionintent")),
            ("task", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="reservations", to="agentguard.agenttask")),
        ]),
        migrations.CreateModel(name="VerificationRun", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("verdict", models.CharField(choices=[("PASS", "Pass"), ("FAIL", "Fail"), ("INCONCLUSIVE", "Inconclusive")], max_length=20)),
            ("required_checks_passed", models.BooleanField(default=False)), ("evidence", models.JSONField(default=dict)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("task", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="verification_runs", to="agentguard.agenttask")),
        ]),
        migrations.CreateModel(name="ConditionalPayment", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ("amount_minor", models.BigIntegerField(validators=[django.core.validators.MinValueValidator(1)])),
            ("currency", models.CharField(choices=[("USD", "USD ($)"), ("BDT", "BDT (৳)"), ("CNY", "CNY (¥)")], max_length=3)),
            ("status", models.CharField(choices=[("FUNDED", "Funded"), ("RELEASED", "Released"), ("REFUNDED", "Refunded"), ("DISPUTED", "Disputed")], default="FUNDED", max_length=20)),
            ("idempotency_key", models.CharField(max_length=120, unique=True)), ("dispute_opened_at", models.DateTimeField(blank=True, null=True)),
            ("dispute_reason", models.CharField(blank=True, max_length=240)), ("resolution_reason", models.CharField(blank=True, max_length=240)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("payee_account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="received_payments", to="wallet.walletaccount")),
            ("payer_account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="funded_payments", to="wallet.walletaccount")),
            ("resolved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ("settlement_transaction", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to="wallet.ledgertransaction")),
            ("task", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="payment", to="agentguard.agenttask")),
        ]),
        migrations.AddConstraint(model_name="taskpolicyversion", constraint=models.UniqueConstraint(fields=("task", "version"), name="task_policy_version_unique")),
    ]
