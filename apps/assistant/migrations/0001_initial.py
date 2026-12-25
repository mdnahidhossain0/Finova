import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="Conversation",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("title", models.CharField(max_length=160)),
                ("intent", models.CharField(choices=[("PURCHASE", "Purchase"), ("SERVICE", "Service"), ("BUDGET", "Budget"), ("PROJECT_PLAN", "Project Plan"), ("COMPARE", "Compare"), ("CONTINUE", "Continue"), ("UNKNOWN", "Unknown")], default="UNKNOWN", max_length=20)),
                ("status", models.CharField(choices=[("ACTIVE", "Active"), ("WAITING", "Waiting"), ("COMPLETE", "Complete"), ("FAILED", "Failed")], default="ACTIVE", max_length=20)),
                ("requirements", models.JSONField(default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="assistant_conversations", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("-updated_at",)},
        ),
        migrations.CreateModel(
            name="Message",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("role", models.CharField(choices=[("USER", "User"), ("ASSISTANT", "Assistant"), ("SYSTEM", "System")], max_length=20)),
                ("content", models.TextField(max_length=8000)),
                ("metadata", models.JSONField(default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("conversation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="messages", to="assistant.conversation")),
            ],
            options={"ordering": ("created_at", "pk")},
        ),
    ]
