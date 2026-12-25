import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("agentguard", "0002_conditionalpayment_permissions")]
    operations = [
        migrations.CreateModel(
            name="AcceptanceCriterion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("description", models.CharField(max_length=240)),
                ("required", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("policy", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="criteria", to="agentguard.taskpolicyversion")),
                ("task", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="criteria", to="agentguard.agenttask")),
            ],
        ),
        migrations.CreateModel(
            name="TaskArtifact",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("text", models.TextField(blank=True)),
                ("file", models.FileField(blank=True, upload_to="task-artifacts/%Y/%m/")),
                ("original_name", models.CharField(blank=True, max_length=180)),
                ("sha256", models.CharField(max_length=64)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("submitted_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
                ("task", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="artifacts", to="agentguard.agenttask")),
            ],
        ),
    ]
