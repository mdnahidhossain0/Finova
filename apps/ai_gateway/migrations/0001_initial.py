import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="AIProviderConfig",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=80, unique=True)),
                ("provider", models.CharField(choices=[("GEMINI", "Gemini"), ("GROQ", "Groq"), ("OPENAI", "Openai"), ("OPENAI_COMPATIBLE", "Openai Compatible")], max_length=30)),
                ("model_name", models.CharField(max_length=120)),
                ("base_url", models.URLField(blank=True)),
                ("credential_ciphertext", models.BinaryField()),
                ("credential_nonce", models.BinaryField()),
                ("key_version", models.CharField(max_length=20)),
                ("enabled", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ],
        )
    ]

