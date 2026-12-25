"""AI assistant conversations, mirroring apps/assistant/views.py through the same services."""

from datetime import timedelta

from django.db import transaction
from django.http import Http404
from django.utils import timezone

from apps.assistant.forms import MessageForm, RenameConversationForm
from apps.assistant.models import Conversation, Message, PartnerApp
from apps.assistant.services import (
    delete_conversation as delete_conversation_service,
    delete_message as delete_message_service,
    rename_conversation,
    respond_to_message,
    set_conversation_starred,
)
from apps.research.models import ResearchSource

from ..http import ApiError, api_view, form_data, iso, json_response, paginate, parse_json, raise_form_errors

MESSAGE_LIMIT = 100


def _conversation(user, conversation_id):
    item = Conversation.objects.filter(pk=conversation_id, owner=user, deleted_at__isnull=True).first()
    if item is None:
        raise Http404
    return item


def serialize_conversation(item):
    return {
        "id": str(item.pk),
        "title": item.title,
        "intent": item.intent,
        "status": item.status,
        "starred": item.starred_at is not None,
        "starred_at": iso(item.starred_at),
        "created_at": iso(item.created_at),
        "updated_at": iso(item.updated_at),
    }


def serialize_message(item):
    deleted = item.deleted_at is not None
    return {
        "id": item.pk,
        "role": item.role,
        "content": "" if deleted else item.content,
        "deleted": deleted,
        "mode": (item.metadata or {}).get("mode"),
        "proposed_action": (item.metadata or {}).get("proposed_action"),
        "created_at": iso(item.created_at),
    }


def serialize_source(item):
    return {
        "id": str(item.pk),
        "title": item.title,
        "url": item.url,
        "snippet": item.snippet,
        "evidence": item.evidence[:500],
        "status": item.status,
        "observed_at": iso(item.observed_at),
    }


def _detail(conversation):
    recent = list(conversation.messages.order_by("-created_at", "-pk")[:MESSAGE_LIMIT])
    recent.reverse()
    return {
        "conversation": serialize_conversation(conversation),
        "messages": [serialize_message(item) for item in recent],
        "sources": [serialize_source(item) for item in conversation.sources.order_by("-observed_at")[:30]],
    }


def _content(data):
    form = MessageForm(form_data(data, ("content",)))
    if not form.is_valid():
        raise_form_errors(form)
    return form.cleaned_data["content"]


@api_view(["GET", "POST"])
def conversations(request):
    if request.method == "POST":
        content = _content(parse_json(request))
        # Same double-submit guard as the web: one conversation per message within 15 seconds.
        recent = Conversation.objects.filter(
            owner=request.user,
            deleted_at__isnull=True,
            title=content[:160],
            created_at__gte=timezone.now() - timedelta(seconds=15),
        ).first()
        if recent:
            return json_response(_detail(recent))
        # One transaction, so a rejected first message does not leave an empty conversation.
        with transaction.atomic():
            conversation = Conversation.objects.create(owner=request.user, title=content[:160])
            respond_to_message(conversation=conversation, content=content)
        conversation.refresh_from_db()
        return json_response(_detail(conversation), status=201)
    active = Conversation.objects.filter(owner=request.user, deleted_at__isnull=True)
    if request.GET.get("starred") == "1":
        items = active.filter(starred_at__isnull=False).order_by("-starred_at")
    elif request.GET.get("starred") == "0":
        items = active.filter(starred_at__isnull=True).order_by("-updated_at")
    else:
        items = active.order_by("-updated_at")
    return json_response(paginate(request, items, serialize_conversation, default_size=30))


@api_view(["GET", "PATCH", "DELETE"])
def conversation(request, conversation_id):
    item = _conversation(request.user, conversation_id)
    if request.method == "DELETE":
        delete_conversation_service(conversation=item, actor=request.user)
        return json_response({"deleted": True})
    if request.method == "PATCH":
        data = parse_json(request)
        if "title" in data:
            form = RenameConversationForm(form_data(data, ("title",)))
            if not form.is_valid():
                raise_form_errors(form)
            item = rename_conversation(conversation=item, actor=request.user, title=form.cleaned_data["title"])
        if "starred" in data:
            if not isinstance(data["starred"], bool):
                raise ApiError(400, "validation_error", "starred must be true or false.", {"starred": ["Must be true or false."]})
            item = set_conversation_starred(conversation=item, actor=request.user, starred=data["starred"])
        item = _conversation(request.user, conversation_id)
    return json_response(_detail(item))


@api_view(["POST"])
def send_message(request, conversation_id):
    item = _conversation(request.user, conversation_id)
    content = _content(parse_json(request))
    last = item.messages.filter(role=Message.Role.USER, deleted_at__isnull=True).order_by("-created_at").first()
    duplicate = last and last.content == content and last.created_at >= timezone.now() - timedelta(seconds=5)
    if not duplicate:
        respond_to_message(conversation=item, content=content)
    return json_response(_detail(_conversation(request.user, conversation_id)), status=200 if duplicate else 201)


@api_view(["DELETE", "POST"])
def delete_message(request, conversation_id, message_id):
    item = _conversation(request.user, conversation_id)
    message = Message.objects.filter(pk=message_id, conversation=item).first()
    if message is None:
        raise Http404
    delete_message_service(message=message, actor=request.user)
    return json_response(_detail(_conversation(request.user, conversation_id)))


@api_view(["POST"])
def research(request, conversation_id):
    from apps.research.dispatch import queue_research

    item = _conversation(request.user, conversation_id)
    started = queue_research(conversation=item, actor=request.user)
    return json_response({"started": started, "detail": "Research started. Refresh shortly for sources." if started else "Research is already in progress."}, status=202)


@api_view(["POST"])
def fetch_source(request, source_id):
    from apps.research.tasks import fetch_source as fetch_task

    source = ResearchSource.objects.filter(
        pk=source_id, owner=request.user, conversation__isnull=False, conversation__deleted_at__isnull=True,
    ).first()
    if source is None:
        raise Http404
    fetch_task.delay(str(source.pk))
    return json_response({"queued": True}, status=202)


@api_view(["POST"])
def save_budget(request, conversation_id):
    from apps.budgets.services import save_conversation_budget

    from .budgets import serialize_estimate

    estimate = save_conversation_budget(conversation=_conversation(request.user, conversation_id), owner=request.user)
    return json_response({"budget": serialize_estimate(estimate)}, status=201)


@api_view(["POST"])
def save_plan(request, conversation_id):
    from apps.budgets.services import save_conversation_plan

    from .budgets import serialize_plan

    plan = save_conversation_plan(conversation=_conversation(request.user, conversation_id), owner=request.user)
    return json_response({"plan": serialize_plan(plan)}, status=201)


def _serialize_app(item):
    return {"slug": item.slug, "name": item.name, "description": item.description, "category": item.category, "purchase_enabled": item.purchase_enabled}


@api_view(["GET"])
def partner_apps(request):
    items = PartnerApp.objects.filter(status=PartnerApp.Status.ACTIVE).order_by("name")
    return json_response({"results": [_serialize_app(item) for item in items]})


@api_view(["GET"])
def partner_app(request, slug):
    from apps.shopping.models import CatalogItem

    from .shopping import serialize_item

    item = PartnerApp.objects.filter(slug=slug, status=PartnerApp.Status.ACTIVE).first()
    if item is None:
        raise Http404
    products = CatalogItem.objects.filter(seller=item.catalog_seller, in_stock=True).order_by("price_minor", "title")[:50]
    return json_response({"app": _serialize_app(item), "products": [serialize_item(product) for product in products]})

