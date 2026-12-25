import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("audit", "0001_initial")]
    operations = [migrations.CreateModel(name="OperationalRun", fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("kind", models.CharField(max_length=40)), ("status", models.CharField(max_length=20)), ("result", models.JSONField(default=dict)), ("created_at", models.DateTimeField(auto_now_add=True)), ("started_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL))])]
