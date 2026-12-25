from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from kombu.exceptions import OperationalError

from apps.assistant.models import Conversation, Message
from apps.audit.models import AuditEvent
from apps.audit.services import record_event
from security.authorization import require_activity_access


def research_configured():
    provider = settings.RESEARCH_SEARCH_PROVIDER.upper()
    return bool({
        "TAVILY": settings.TAVILY_API_KEY,
        "SEARXNG": settings.SEARXNG_BASE_URL,
        "BRAVE": settings.BRAVE_SEARCH_API_KEY,
    }.get(provider))


@transaction.atomic
def queue_research(*, conversation, actor):
    require_activity_access(actor)
    conversation = Conversation.objects.select_for_update().get(pk=conversation.pk, owner=actor, deleted_at__isnull=True)
    if not research_configured():
        raise ValidationError("Web research is not connected yet. Browse Connected apps for available products.")
    if conversation.status == Conversation.Status.WAITING and conversation.updated_at > timezone.now() - timedelta(minutes=3):
        return False
    if AuditEvent.objects.filter(
        actor=actor, action="assistant.research_queued", created_at__gte=timezone.now() - timedelta(hours=1),
    ).count() >= 10:
        raise ValidationError("Research limit reached. Please try again later.")
    conversation.status = Conversation.Status.WAITING
    conversation.save(update_fields=("status", "updated_at"))
    record_event(actor=actor, action="assistant.research_queued", obj=conversation, outcome="QUEUED")

    def dispatch():
        from .tasks import research_conversation
        try:
            research_conversation.apply_async(args=[str(conversation.pk)], retry=False)
        except (OperationalError, OSError):
            with transaction.atomic():
                current = Conversation.objects.select_for_update().get(pk=conversation.pk)
                if current.deleted_at:
                    return
                current.status = Conversation.Status.FAILED
                current.save(update_fields=("status", "updated_at"))
                Message.objects.create(
                    conversation=current, role=Message.Role.ASSISTANT,
                    content="Research couldn't start. Please try again shortly.",
                )
    transaction.on_commit(dispatch)
    return True
