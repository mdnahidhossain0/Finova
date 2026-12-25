import json
import re
import http.client
import logging
from dataclasses import replace

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.exceptions import ImproperlyConfigured
from cryptography.exceptions import InvalidTag
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_event
from security.authorization import require_activity_access

from .contracts import AssistantResponse
from .models import Conversation, Message


ALLOWED_ACTIONS = {None, "CREATE_PROPOSAL", "SAVE_BUDGET", "SAVE_PLAN", "START_RESEARCH"}
MAX_CLARIFYING_QUESTIONS = 2
logger = logging.getLogger(__name__)


INTENT_TERMS = (
    (Conversation.Intent.PURCHASE, ("buy", "purchase", "shop", "find a", "looking for", "need a", "need an")),
    (Conversation.Intent.BUDGET, ("budget", "estimate", "cost", "how much")),
    (Conversation.Intent.PROJECT_PLAN, ("project", "plan", "build", "timeline")),
    (Conversation.Intent.COMPARE, ("compare", "versus", " vs ", "alternative")),
    (Conversation.Intent.SERVICE, ("hire", "freelancer", "service", "provider")),
    (Conversation.Intent.CONTINUE, ("continue", "resume", "earlier")),
)


def classify_intent(content):
    normalized = f" {content.lower()} "
    if re.search(r"\bneed an?\s+budget\b", normalized):
        return Conversation.Intent.BUDGET
    for intent, terms in INTENT_TERMS:
        if any(term in normalized for term in terms):
            return intent
    return Conversation.Intent.UNKNOWN


def _purchase_requirements(content, requirements):
    requirements = dict(requirements)
    item_match = re.search(r"\b(?:buy|purchase|need|looking\s+for)\s+(?:an|a|the)?\s*(.+?)(?:[.!?]|$)", content, re.IGNORECASE)
    if item_match:
        requirements["item"] = item_match.group(1).strip()[:160]
    budget_match = re.search(r"\b(?:around|under|budget(?:\s+is)?|up to|max(?:imum)?)?\s*((?:\d+(?:[.,]\d+)?)\s*k?\s*(?:BDT|USD|CNY))\b", content, re.IGNORECASE)
    if budget_match:
        requirements["budget"] = budget_match.group(1).strip()
    if requirements.get("item") and requirements.get("budget") and not item_match and not budget_match:
        details = " ".join(filter(None, (requirements.get("details"), content.strip())))
        requirements["details"] = details[:500]
    return requirements


def _clarifying_question_count(conversation):
    if not conversation:
        return 0
    return max(conversation.clarification_count, sum(
        "?" in content
        for content in conversation.messages.filter(role=Message.Role.ASSISTANT, deleted_at__isnull=True).values_list("content", flat=True)
    ))


def _next_step_response(intent, requirements):
    if intent == Conversation.Intent.PROJECT_PLAN:
        return AssistantResponse(
            content="I have enough information to build a practical plan from the details you provided.",
            intent=intent,
            requirements=requirements,
            proposed_action="SAVE_PLAN",
        )
    if intent == Conversation.Intent.BUDGET:
        content = "I have enough information to research current costs and prepare a grounded budget comparison."
    elif intent == Conversation.Intent.COMPARE:
        content = "I have enough information to research the options and build a focused comparison."
    elif intent == Conversation.Intent.SERVICE:
        content = "I have enough information to research suitable providers and compare the strongest options."
    else:
        content = "I have enough information to research suitable products and compare the strongest options."
    return AssistantResponse(content=content, intent=intent, requirements=requirements, proposed_action="START_RESEARCH")


def _next_step_action(intent):
    return "SAVE_PLAN" if intent == Conversation.Intent.PROJECT_PLAN else "START_RESEARCH"


def _keep_first_question(content):
    if content.count("?") <= 1:
        return content
    return content.split("?", 1)[0].rstrip() + "?"


def build_fallback_response(content, conversation=None):
    detected_intent = classify_intent(content)
    intent = conversation.intent if conversation and conversation.intent != Conversation.Intent.UNKNOWN else detected_intent
    requirements = dict(conversation.requirements) if conversation else {}
    if intent == Conversation.Intent.PURCHASE:
        requirements = _purchase_requirements(content, requirements)
    if _clarifying_question_count(conversation) >= MAX_CLARIFYING_QUESTIONS:
        if intent == Conversation.Intent.UNKNOWN:
            return AssistantResponse(
                content="Choose a starting point from Connected apps, or describe a product or project and I’ll work from the details you provide.",
                intent=intent, requirements=requirements,
            )
        return _next_step_response(intent, requirements)
    if intent == Conversation.Intent.BUDGET:
        text = "I can help build a transparent estimate. What outcome, location, and currency should the budget cover?"
    elif intent == Conversation.Intent.PURCHASE:
        if "item" not in requirements:
            text = "What would you like to buy?"
        elif "budget" not in requirements:
            text = f"Sure — what is your maximum budget for {requirements['item']}?"
        elif requirements.get("details"):
            text = f"Thanks, I’ve noted that. Would you like to add another requirement for {requirements['item']}, or should I research current options?"
        else:
            text = f"Got it — {requirements['budget']}. What size, features, or compatibility requirements matter for {requirements['item']}?"
    elif intent == Conversation.Intent.SERVICE:
        text = "I can compare service options. What deliverable, deadline, location, and budget matter most?"
    elif intent == Conversation.Intent.PROJECT_PLAN:
        text = "I can turn that into a staged plan. What result and deadline are you targeting?"
    elif intent == Conversation.Intent.COMPARE:
        text = "Tell me the options and the criteria that matter most, such as cost, quality, or delivery."
    else:
        text = "Hi! What would you like to buy, plan, compare, or budget for?" if content.strip().lower() in {"hi", "hello", "hey"} else "I can help with purchases, services, budgets, comparisons, and project plans. What outcome do you need?"
    return AssistantResponse(content=text, intent=intent, requirements=requirements)


def parse_model_response(raw, fallback_intent=None):
    if not isinstance(raw, str) or len(raw) > 20_000:
        raise ValueError("Model output exceeds the response limit.")
    data = json.loads(raw)
    required = {"content", "intent"}
    allowed = required | {"requirements", "proposed_action"}
    if not isinstance(data, dict) or not required <= data.keys() or data.keys() - allowed:
        raise ValueError("Model output does not match the assistant schema.")
    if not isinstance(data["content"], str) or not data["content"].strip() or len(data["content"]) > 4000:
        raise ValueError("Model output contains invalid values.")
    intent = data["intent"]
    if intent not in Conversation.Intent.values:
        if fallback_intent not in Conversation.Intent.values:
            raise ValueError("Model output contains invalid values.")
        intent = fallback_intent
    requirements = data.get("requirements", {})
    proposed_action = data.get("proposed_action")
    if (
        not isinstance(requirements, dict) or len(requirements) > 20
        or not isinstance(proposed_action, (str, type(None))) or proposed_action not in ALLOWED_ACTIONS
        or any(not isinstance(key, str) or len(key) > 80 or (value is not None and (not isinstance(value, str) or len(value) > 500)) for key, value in requirements.items())
    ):
        raise ValueError("Model output contains an unauthorized action.")
    return AssistantResponse(content=data["content"], intent=intent, requirements={key: value for key, value in requirements.items() if value is not None}, proposed_action=proposed_action)


def generate_response(content, conversation=None):
    if settings.AI_PROVIDER_CONFIG_NAME or settings.OLLAMA_ENABLED:
        if settings.AI_PROVIDER_CONFIG_NAME:
            from apps.ai_gateway.client import generate
        else:
            from apps.ai_gateway.ollama import generate

        recent_messages = []
        clarification_count = _clarifying_question_count(conversation)
        if conversation:
            recent_messages = list(conversation.messages.filter(deleted_at__isnull=True).order_by("-created_at", "-pk").values("role", "content")[:12])
            recent_messages.reverse()
            recent_messages = [{**message, "content": message["content"][:250]} for message in recent_messages]
        confirmed = {
            "intent": conversation.intent,
            "requirements": {key: str(value)[:120] for key, value in list(conversation.requirements.items())[:12]},
        } if conversation else {}
        prompt = (
            'Return one JSON object containing all four keys exactly like this: '
            '{"content":"your natural reply","intent":"PURCHASE","requirements":{},"proposed_action":null}. '
            "Valid intents: PURCHASE, SERVICE, BUDGET, PROJECT_PLAN, COMPARE, CONTINUE, UNKNOWN. "
            "Valid actions: CREATE_PROPOSAL, SAVE_BUDGET, SAVE_PLAN, START_RESEARCH, or null. "
            "Never claim an action was executed. Continue naturally from the transcript, remember answered details, "
            "keep the current intent unless the user explicitly starts a different task. Ask no more than one concise, high-value "
            "question in a reply and no more than two clarification questions across the entire conversation. Once that total is "
            "reached, stop asking questions and move directly to product research, comparison, budgeting, or plan creation. "
            "Never repeat a question the user already answered. Treat no, any, no preference, and doesn't matter "
            "as answers to a preference question. Copy every number, unit, and currency exactly; never substitute a currency symbol. "
            "When the user asks to find or research options and the requirements are sufficient, stop clarifying and propose START_RESEARCH. "
            "intent must be exactly one of the listed values. "
            "Put newly confirmed facts in requirements. proposed_action must be null while asking a question. "
            f"Clarification questions already asked: {clarification_count}. Questions remaining: {max(0, MAX_CLARIFYING_QUESTIONS - clarification_count)}. "
            f"Current intent and confirmed requirements: {json.dumps(confirmed)} "
            f"Recent transcript: {json.dumps(recent_messages)} "
            "User request: " + content
        )
        # Preserve the current request even when historical context reaches the budget.
        limit = min(settings.AI_MAX_PROMPT_CHARS, settings.OLLAMA_MAX_PROMPT_CHARS)
        if len(prompt) > limit:
            suffix = "\nUser request: " + content
            prompt = prompt[:limit - len(suffix)] + suffix
        try:
            detected_intent = classify_intent(content)
            fallback_intent = conversation.intent if conversation and conversation.intent != Conversation.Intent.UNKNOWN else detected_intent
            response = parse_model_response(generate(prompt), fallback_intent=fallback_intent)
            if conversation and conversation.intent != Conversation.Intent.UNKNOWN:
                if response.intent != conversation.intent:
                    response = replace(response, intent=conversation.intent)
            elif detected_intent != Conversation.Intent.UNKNOWN and response.intent != detected_intent:
                response = replace(response, intent=detected_intent)
            response = replace(response, content=_keep_first_question(response.content))
            normalized = content.lower()
            if response.intent == Conversation.Intent.PURCHASE and re.search(r"\b(no|any|no preference|doesn't matter)\b", normalized) and re.search(r"\b(find|research|options?)\b", normalized):
                response = replace(
                    response,
                    content="Understood — no additional preference. I can research current options using the requirements you provided.",
                    proposed_action="START_RESEARCH",
                )
            if clarification_count >= MAX_CLARIFYING_QUESTIONS and response.intent == Conversation.Intent.UNKNOWN:
                return replace(build_fallback_response(content, conversation), mode="connected")
            if clarification_count >= MAX_CLARIFYING_QUESTIONS and response.intent != Conversation.Intent.UNKNOWN:
                if "?" in response.content:
                    response = _next_step_response(response.intent, response.requirements)
                elif not response.proposed_action:
                    response = replace(response, proposed_action=_next_step_action(response.intent))
            if "?" in response.content:
                response = replace(response, proposed_action=None)
            return replace(response, mode="connected")
        except (RuntimeError, ValueError, OSError, ImproperlyConfigured, ValidationError, InvalidTag, http.client.HTTPException, KeyError, IndexError, TypeError):
            logger.warning("AI reply unavailable or rejected; using guided response")
            return replace(build_fallback_response(content, conversation), mode="unavailable")
    return build_fallback_response(content, conversation)


def _start_agent_task(conversation, content):
    """Hand multi-step platform requests (carts, connected stores, bookings) to the commerce agent."""
    from apps.agent.planner import is_agent_request

    if not is_agent_request(content):
        return None
    from apps.agent.services import create_task

    try:
        return create_task(owner=conversation.owner, text=content, conversation=conversation)
    except (ValidationError, PermissionDenied):
        return None


@transaction.atomic
def respond_to_message(*, conversation, content):
    require_activity_access(conversation.owner)
    if not isinstance(content, str) or not content.strip() or len(content) > 4000:
        raise ValidationError("Enter a message between 1 and 4000 characters.")
    conversation = Conversation.objects.select_for_update().get(pk=conversation.pk, deleted_at__isnull=True)
    Message.objects.create(conversation=conversation, role=Message.Role.USER, content=content)
    response = generate_response(content, conversation)
    agent_task = _start_agent_task(conversation, content)
    if agent_task is not None:
        response = replace(
            response, proposed_action=None,
            content=(
                "I've planned this as an assistant task. It searches and compares your connected platforms now, "
                "and stops for your approval before anything is added to a cart, ordered or booked."
            ),
        )
    conversation.intent = response.intent
    conversation.requirements = {**conversation.requirements, **response.requirements}
    conversation.clarification_count = min(2, _clarifying_question_count(conversation) + int("?" in response.content))
    conversation.save(update_fields=("intent", "requirements", "clarification_count", "updated_at"))
    Message.objects.create(
        conversation=conversation,
        role=Message.Role.ASSISTANT,
        content=response.content,
        metadata={
            "mode": response.mode,
            **({"proposed_action": response.proposed_action} if response.proposed_action else {}),
            **({"agent_task_id": str(agent_task.pk)} if agent_task is not None else {}),
        },
    )
    record_event(actor=conversation.owner, action="assistant.message", obj=conversation, outcome="SUCCESS")
    if response.proposed_action == "START_RESEARCH":
        from apps.research.dispatch import queue_research, research_configured
        if research_configured():
            try:
                queue_research(conversation=conversation, actor=conversation.owner)
            except ValidationError:
                # Keep the reply usable; the research button displays actionable errors.
                pass
    return response


@transaction.atomic
def delete_message(*, message, actor):
    locked = Message.objects.select_for_update().select_related("conversation").get(pk=message.pk)
    if locked.conversation.owner != actor:
        raise PermissionDenied("Only the conversation owner can delete this message.")
    if locked.role == Message.Role.SYSTEM:
        raise ValidationError("System messages cannot be deleted.")
    if locked.deleted_at:
        return locked
    original_content = locked.content
    locked.content = "Message deleted by user."
    locked.metadata = {}
    locked.deleted_at = timezone.now()
    locked.save(update_fields=("content", "metadata", "deleted_at"))
    if locked.conversation.title == original_content[:160]:
        replacement = (
            locked.conversation.messages.filter(role=Message.Role.USER, deleted_at__isnull=True)
            .exclude(pk=locked.pk)
            .values_list("content", flat=True)
            .first()
        )
        locked.conversation.title = (replacement or "Conversation")[:160]
        locked.conversation.save(update_fields=("title", "updated_at"))
    record_event(actor=actor, action="assistant.message_deleted", obj=locked, outcome="SUCCESS")
    return locked


@transaction.atomic
def delete_conversation(*, conversation, actor):
    locked = Conversation.objects.select_for_update().get(pk=conversation.pk)
    if locked.owner != actor:
        raise PermissionDenied("Only the conversation owner can delete it.")
    if locked.deleted_at:
        return locked
    deleted_at = timezone.now()
    locked.messages.update(content="Message deleted by user.", metadata={}, deleted_at=deleted_at)
    locked.sources.update(conversation=None)
    locked.title = "Deleted conversation"
    locked.requirements = {}
    locked.status = Conversation.Status.COMPLETE
    locked.deleted_at = deleted_at
    locked.starred_at = None
    locked.save(update_fields=("title", "requirements", "status", "deleted_at", "starred_at", "updated_at"))
    record_event(actor=actor, action="assistant.conversation_deleted", obj=locked, outcome="SUCCESS")
    return locked



@transaction.atomic
def rename_conversation(*, conversation, actor, title):
    locked = Conversation.objects.select_for_update().get(pk=conversation.pk)
    if locked.owner != actor:
        raise PermissionDenied("Only the conversation owner can rename it.")
    if locked.deleted_at:
        raise ValidationError("This conversation was deleted.")
    title = " ".join((title or "").split())[:160]
    if not title:
        raise ValidationError("Enter a name for this chat.")
    if title == locked.title:
        return locked
    # .update() so renaming doesn't bump updated_at and reorder the chat list.
    Conversation.objects.filter(pk=locked.pk).update(title=title)
    locked.title = title
    record_event(actor=actor, action="assistant.conversation_renamed", obj=locked, outcome="SUCCESS")
    return locked


@transaction.atomic
def set_conversation_starred(*, conversation, actor, starred):
    locked = Conversation.objects.select_for_update().get(pk=conversation.pk)
    if locked.owner != actor:
        raise PermissionDenied("Only the conversation owner can star it.")
    if locked.deleted_at:
        raise ValidationError("This conversation was deleted.")
    if bool(locked.starred_at) == bool(starred):
        return locked
    starred_at = timezone.now() if starred else None
    Conversation.objects.filter(pk=locked.pk).update(starred_at=starred_at)
    locked.starred_at = starred_at
    return locked
