import uuid

from django.conf import settings
from django.db import models


class ResearchSource(models.Model):
    class Status(models.TextChoices):
        DISCOVERED = "DISCOVERED"
        FETCHED = "FETCHED"
        VERIFIED = "VERIFIED"
        UNAVAILABLE = "UNAVAILABLE"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="research_sources", on_delete=models.PROTECT)
    conversation = models.ForeignKey("assistant.Conversation", null=True, blank=True, related_name="sources", on_delete=models.CASCADE)
    url = models.URLField(max_length=1000)
    title = models.CharField(max_length=300)
    snippet = models.TextField(max_length=4000, blank=True)
    evidence = models.TextField(max_length=12000, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DISCOVERED)
    observed_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

