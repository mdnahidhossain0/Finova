import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="BudgetEstimate",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("version", models.PositiveIntegerField(default=1)),
                ("title", models.CharField(max_length=160)),
                ("scope_summary", models.TextField(max_length=2000)),
                ("currency", models.CharField(choices=[("USD", "USD ($)"), ("BDT", "BDT (৳)"), ("CNY", "CNY (¥)")], max_length=3)),
                ("low_estimate_minor", models.BigIntegerField(blank=True, null=True)),
                ("typical_estimate_minor", models.BigIntegerField(blank=True, null=True)),
                ("high_estimate_minor", models.BigIntegerField(blank=True, null=True)),
                ("line_items", models.JSONField(default=list)),
                ("assumptions", models.JSONField(default=list)),
                ("exclusions", models.JSONField(default=list)),
                ("confidence", models.CharField(choices=[("INSUFFICIENT", "Insufficient"), ("LOW", "Low"), ("MEDIUM", "Medium"), ("HIGH", "High")], default="INSUFFICIENT", max_length=20)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="budget_estimates", to=settings.AUTH_USER_MODEL)),
                ("parent", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="revisions", to="budgets.budgetestimate")),
            ],
            options={"ordering": ("-created_at",)},
        ),
        migrations.CreateModel(
            name="ProjectPlan",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("title", models.CharField(max_length=160)),
                ("summary", models.TextField(max_length=2000)),
                ("requirements", models.JSONField(default=list)),
                ("deliverables", models.JSONField(default=list)),
                ("dependencies", models.JSONField(default=list)),
                ("risks", models.JSONField(default=list)),
                ("next_actions", models.JSONField(default=list)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="project_plans", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("-created_at",)},
        ),
    ]
