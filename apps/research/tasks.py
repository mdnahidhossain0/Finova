from celery import shared_task
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.assistant.models import Conversation, Message
from apps.audit.services import record_event
from security.authorization import require_activity_access
from apps.ai_gateway.client import minimize_prompt

from .models import ResearchSource
from .services import extract_text, fetch_public_page, search_web, validate_public_https_url


@shared_task
def research_conversation(conversation_id):
    conversation = Conversation.objects.filter(pk=conversation_id, deleted_at__isnull=True).select_related("owner").first()
    if conversation is None:
        return
    try:
        require_activity_access(conversation.owner)
    except PermissionDenied:
        Conversation.objects.filter(pk=conversation.pk).update(status=Conversation.Status.FAILED)
        return
    query = " ".join([conversation.title, *(str(value) for value in conversation.requirements.values())])
    try:
        results = search_web(minimize_prompt(query or conversation.title))
        sources = []
        for result in results:
            try:
                validate_public_https_url(result["url"])
            except ValidationError:
                continue
            sources.append(ResearchSource(owner=conversation.owner, conversation=conversation, observed_at=timezone.now(), **result))
        conversation.status = Conversation.Status.ACTIVE
        content = f"Research completed with {len(sources)} traceable sources."
        outcome = "SUCCESS"
    except (RuntimeError, ValidationError, PermissionDenied) as exc:
        conversation.status = Conversation.Status.FAILED
        content = "Research is unavailable. No source or price claim was created."
        if str(exc).endswith("is not configured."):
            content = "Web research is not connected yet. Browse Connected apps for available products."
        outcome = "FAILED"
    with transaction.atomic():
        current = Conversation.objects.select_for_update().get(pk=conversation.pk)
        if current.deleted_at:
            return
        try:
            require_activity_access(current.owner)
        except PermissionDenied:
            Conversation.objects.filter(pk=current.pk).update(status=Conversation.Status.FAILED)
            return
        if outcome == "SUCCESS":
            ResearchSource.objects.bulk_create(sources)
        current.status = conversation.status
        current.save(update_fields=("status", "updated_at"))
        Message.objects.create(conversation=current, role=Message.Role.ASSISTANT, content=content)
        record_event(actor=current.owner, action="assistant.research", obj=current, outcome=outcome)


@shared_task
def fetch_source(source_id):
    source = ResearchSource.objects.select_related("owner").get(pk=source_id)
    try:
        require_activity_access(source.owner)
    except PermissionDenied:
        return
    if source.conversation_id is None or source.conversation.deleted_at:
        return
    try:
        source.evidence = extract_text(fetch_public_page(source.url))
        source.status = ResearchSource.Status.FETCHED
        outcome = "SUCCESS"
    except ValidationError:
        source.evidence = ""
        source.status = ResearchSource.Status.UNAVAILABLE
        outcome = "FAILED"
    source.save(update_fields=("evidence", "status"))
    record_event(actor=source.owner, action="research.source_fetched", obj=source, outcome=outcome)


