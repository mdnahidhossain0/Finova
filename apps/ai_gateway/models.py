from django.conf import settings
from django.db import models


class AIProviderConfig(models.Model):
    class Provider(models.TextChoices):
        GEMINI = "GEMINI"
        GROQ = "GROQ"
        OPENAI = "OPENAI"
        OPENAI_COMPATIBLE = "OPENAI_COMPATIBLE"
        OLLAMA = "OLLAMA"

    name = models.CharField(max_length=80, unique=True)
    provider = models.CharField(max_length=30, choices=Provider.choices)
    model_name = models.CharField(max_length=120)
    base_url = models.URLField(blank=True)
    credential_ciphertext = models.BinaryField()
    credential_nonce = models.BinaryField()
    key_version = models.CharField(max_length=20)
    enabled = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

