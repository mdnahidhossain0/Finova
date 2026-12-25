from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from django.utils.http import url_has_allowed_host_and_scheme

from .forms import MessageForm, RenameConversationForm
from .models import Conversation, Message, PartnerApp
from .services import (
    delete_conversation as delete_conversation_service,
    delete_message as delete_message_service,
    rename_conversation as rename_conversation_service,
    respond_to_message,
    set_conversation_starred,
)


def _back_to(request, conversation):
    """Return to the page the action came from (chat list or the chat itself)."""
    target = request.POST.get("next", "")
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(target)
    return redirect("assistant:detail", conversation_id=conversation.pk)


@login_required
def index(request):
    active = Conversation.objects.filter(owner=request.user, deleted_at__isnull=True)
    return render(request, "assistant/index.html", {
        "starred_conversations": active.filter(starred_at__isnull=False).order_by("-starred_at")[:30],
        "conversations": active.filter(starred_at__isnull=True)[:30],
    })


@login_required
def new(request):
    form = MessageForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        content = form.cleaned_data["content"]
        recent = Conversation.objects.filter(
            owner=request.user,
            deleted_at__isnull=True,
            title=content[:160],
            created_at__gte=timezone.now() - timedelta(seconds=15),
        ).first()
        if recent:
            return redirect("assistant:detail", conversation_id=recent.pk)
        conversation = Conversation.objects.create(owner=request.user, title=content[:160])
        try:
            respond_to_message(conversation=conversation, content=content)
        except ValidationError as exc:
            form.add_error(None, "; ".join(exc.messages))
            return render(request, "assistant/new.html", {"form": form})
        return redirect("assistant:detail", conversation_id=conversation.pk)
    return render(request, "assistant/new.html", {"form": form})


@login_required
def detail(request, conversation_id):
    conversation = get_object_or_404(Conversation, pk=conversation_id, owner=request.user, deleted_at__isnull=True)
    form = MessageForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        content = form.cleaned_data["content"]
        last_msg = conversation.messages.filter(role=Message.Role.USER, deleted_at__isnull=True).order_by("-created_at").first()
        if not (last_msg and last_msg.content == content and last_msg.created_at >= timezone.now() - timedelta(seconds=5)):
            try:
                respond_to_message(conversation=conversation, content=content)
            except ValidationError as exc:
                messages.error(request, "; ".join(exc.messages))
        return redirect("assistant:detail", conversation_id=conversation.pk)
    recent_messages = list(conversation.messages.order_by("-created_at", "-pk")[:100])
    recent_messages.reverse()
    return render(request, "assistant/detail.html", {"conversation": conversation, "form": form, "conversation_messages": recent_messages, "sources": conversation.sources.order_by("-observed_at")[:30]})


@login_required
@require_POST
def delete_message(request, conversation_id, message_id):
    conversation = get_object_or_404(Conversation, pk=conversation_id, owner=request.user, deleted_at__isnull=True)
    message = get_object_or_404(Message, pk=message_id, conversation=conversation)
    try:
        delete_message_service(message=message, actor=request.user)
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
    else:
        messages.success(request, "Message deleted.")
    return redirect("assistant:detail", conversation_id=conversation.pk)


@login_required
def delete_conversation(request, conversation_id):
    conversation = get_object_or_404(Conversation, pk=conversation_id, owner=request.user, deleted_at__isnull=True)
    if request.method == "POST":
        delete_conversation_service(conversation=conversation, actor=request.user)
        messages.success(request, "Conversation deleted.")
        return redirect("assistant:index")
    return render(request, "assistant/delete_conversation.html", {"conversation": conversation})


@login_required
def rename_conversation(request, conversation_id):
    conversation = get_object_or_404(Conversation, pk=conversation_id, owner=request.user, deleted_at__isnull=True)
    form = RenameConversationForm(request.POST or None, initial={"title": conversation.title})
    if request.method == "POST":
        if form.is_valid():
            try:
                rename_conversation_service(conversation=conversation, actor=request.user, title=form.cleaned_data["title"])
            except ValidationError as exc:
                form.add_error("title", "; ".join(exc.messages))
            else:
                messages.success(request, "Chat renamed.")
                return _back_to(request, conversation)
        return render(request, "assistant/rename_conversation.html", {"conversation": conversation, "form": form}, status=400)
    return render(request, "assistant/rename_conversation.html", {"conversation": conversation, "form": form})


@login_required
@require_POST
def star_conversation(request, conversation_id):
    conversation = get_object_or_404(Conversation, pk=conversation_id, owner=request.user, deleted_at__isnull=True)
    starred = request.POST.get("starred") == "1"
    set_conversation_starred(conversation=conversation, actor=request.user, starred=starred)
    messages.success(request, "Chat starred." if starred else "Chat removed from starred.")
    return _back_to(request, conversation)


@login_required
def apps(request):
    from apps.connectors.services import provider_cards

    partner_apps = PartnerApp.objects.filter(status=PartnerApp.Status.ACTIVE)
    return render(request, "assistant/apps.html", {"partner_apps": partner_apps, "provider_cards": provider_cards(request.user)})


@login_required
def app_detail(request, slug):
    partner_app = get_object_or_404(PartnerApp, slug=slug, status=PartnerApp.Status.ACTIVE)
    from apps.shopping.models import CatalogItem

    products = CatalogItem.objects.filter(seller=partner_app.catalog_seller, in_stock=True).order_by("price_minor", "title")[:50]
    return render(request, "assistant/app_detail.html", {"partner_app": partner_app, "products": products})


@login_required
@require_POST
def research(request, conversation_id):
    conversation = get_object_or_404(Conversation, pk=conversation_id, owner=request.user, deleted_at__isnull=True)
    from apps.research.dispatch import queue_research
    try:
        started = queue_research(conversation=conversation, actor=request.user)
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
    else:
        messages.info(request, "Research started. Refresh this conversation shortly for sources." if started else "Research is already in progress.")
    return redirect("assistant:detail", conversation_id=conversation.pk)


@login_required
@require_POST
def save_budget(request, conversation_id):
    conversation = get_object_or_404(Conversation, pk=conversation_id, owner=request.user, deleted_at__isnull=True)
    from apps.budgets.services import save_conversation_budget

    estimate = save_conversation_budget(conversation=conversation, owner=request.user)
    return redirect("budgets:detail", estimate_id=estimate.pk)


@login_required
@require_POST
def save_plan(request, conversation_id):
    conversation = get_object_or_404(Conversation, pk=conversation_id, owner=request.user, deleted_at__isnull=True)
    from apps.budgets.services import save_conversation_plan

    plan = save_conversation_plan(conversation=conversation, owner=request.user)
    return redirect("budgets:plan_detail", plan_id=plan.pk)

