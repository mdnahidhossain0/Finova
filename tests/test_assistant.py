import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from apps.assistant.models import Conversation, Message, PartnerApp
from apps.assistant.services import classify_intent, generate_response, parse_model_response, respond_to_message
from apps.audit.models import AuditEvent
from apps.shopping.models import CatalogItem


pytestmark = pytest.mark.django_db


@pytest.fixture
def users():
    model = get_user_model()
    return (
        model.objects.create_user(email="owner@example.com", password="Assistant-pass-9", is_verified=True),
        model.objects.create_user(email="other@example.com", password="Assistant-pass-9", is_verified=True),
    )


def test_intent_classification_has_deterministic_fallback():
    assert classify_intent("Estimate a budget for a website") == Conversation.Intent.BUDGET
    assert classify_intent("Find a shirt to buy") == Conversation.Intent.PURCHASE
    assert classify_intent("Help me compare options") == Conversation.Intent.COMPARE
    assert classify_intent("I need a NVMe 1TB with a 50K BDT budget") == Conversation.Intent.PURCHASE
    assert classify_intent("I need a budget for a website") == Conversation.Intent.BUDGET


def test_conversation_is_owner_scoped(client, users):
    owner, other = users
    conversation = Conversation.objects.create(owner=owner, title="Private plan")

    client.force_login(other)
    response = client.get(reverse("assistant:detail", args=[conversation.pk]))

    assert response.status_code == 404


def test_posting_message_persists_user_and_safe_assistant_messages(client, users):
    owner, _ = users
    client.force_login(owner)
    response = client.post(reverse("assistant:new"), {"content": "Estimate a budget for a website"})

    conversation = Conversation.objects.get(owner=owner)
    assert response.url == reverse("assistant:detail", args=[conversation.pk])
    assert list(conversation.messages.values_list("role", flat=True)) == [Message.Role.USER, Message.Role.ASSISTANT]
    assert conversation.intent == Conversation.Intent.BUDGET


def test_owner_can_delete_message_content_and_metadata(client, users):
    owner, _ = users
    conversation = Conversation.objects.create(owner=owner, title="Sensitive shopping preference")
    message = Message.objects.create(
        conversation=conversation,
        role=Message.Role.USER,
        content="Sensitive shopping preference",
        metadata={"proposed_action": "START_RESEARCH"},
    )
    client.force_login(owner)

    response = client.post(reverse("assistant:delete_message", args=[conversation.pk, message.pk]))

    message.refresh_from_db()
    conversation.refresh_from_db()
    assert response.url == reverse("assistant:detail", args=[conversation.pk])
    assert message.content == "Message deleted by user."
    assert message.metadata == {}
    assert message.deleted_at is not None
    assert conversation.title == "Conversation"
    assert AuditEvent.objects.filter(actor=owner, action="assistant.message_deleted", object_id=str(message.pk)).exists()


def test_user_cannot_delete_another_users_message(client, users):
    owner, other = users
    conversation = Conversation.objects.create(owner=owner, title="Private message")
    message = Message.objects.create(conversation=conversation, role=Message.Role.USER, content="Owner only")
    client.force_login(other)

    response = client.post(reverse("assistant:delete_message", args=[conversation.pk, message.pk]))

    assert response.status_code == 404
    message.refresh_from_db()
    assert message.deleted_at is None


def test_owner_can_delete_conversation_after_confirmation(client, users):
    owner, _ = users
    conversation = Conversation.objects.create(
        owner=owner,
        title="Private purchase plan",
        requirements={"item": "camera", "budget": "500 USD"},
    )
    message = Message.objects.create(
        conversation=conversation,
        role=Message.Role.USER,
        content="Private purchase plan",
        metadata={"private": "value"},
    )
    client.force_login(owner)

    confirmation = client.get(reverse("assistant:delete_conversation", args=[conversation.pk]))
    response = client.post(reverse("assistant:delete_conversation", args=[conversation.pk]))

    conversation.refresh_from_db()
    message.refresh_from_db()
    assert confirmation.status_code == 200
    assert b"Delete conversation" in confirmation.content
    assert response.url == reverse("assistant:index")
    assert conversation.deleted_at is not None
    assert conversation.title == "Deleted conversation"
    assert conversation.requirements == {}
    assert message.deleted_at is not None
    assert message.content == "Message deleted by user."
    assert message.metadata == {}
    assert client.get(reverse("assistant:detail", args=[conversation.pk])).status_code == 404
    assert conversation not in client.get(reverse("assistant:index")).context["conversations"]
    assert AuditEvent.objects.filter(actor=owner, action="assistant.conversation_deleted", object_id=str(conversation.pk)).exists()


def test_user_cannot_delete_another_users_conversation(client, users):
    owner, other = users
    conversation = Conversation.objects.create(owner=owner, title="Owner only")
    client.force_login(other)

    response = client.post(reverse("assistant:delete_conversation", args=[conversation.pk]))

    assert response.status_code == 404
    conversation.refresh_from_db()
    assert conversation.deleted_at is None


def test_connected_apps_only_show_active_admin_partners_and_scoped_catalog(client, users):
    owner, _ = users
    active = PartnerApp.objects.create(
        name="Partner Market",
        slug="partner-market",
        description="Approved electronics catalog.",
        category="Shopping",
        catalog_seller="Partner Seller",
        status=PartnerApp.Status.ACTIVE,
        purchase_enabled=True,
    )
    PartnerApp.objects.create(
        name="Paused Market",
        slug="paused-market",
        description="Not currently available.",
        catalog_seller="Paused Seller",
        status=PartnerApp.Status.PAUSED,
    )
    item = CatalogItem.objects.create(
        sku="PARTNER-1",
        seller="Partner Seller",
        title="Secure headphones",
        price_minor=4500,
        currency="USD",
        observed_at=timezone.now(),
    )
    CatalogItem.objects.create(
        sku="OTHER-1",
        seller="Other Seller",
        title="Unrelated item",
        price_minor=100,
        currency="USD",
        observed_at=timezone.now(),
    )
    client.force_login(owner)

    response = client.get(reverse("assistant:apps"))
    assert response.status_code == 200
    assert active.name.encode() in response.content
    assert b"Paused Market" not in response.content

    response = client.get(reverse("assistant:app_detail", args=[active.slug]))
    assert response.status_code == 200
    assert item.title.encode() in response.content
    assert b"Unrelated item" not in response.content
    assert reverse("shopping:proposal_create", args=[item.pk]).encode() in response.content


def test_assistant_response_never_executes_financial_actions(users):
    owner, _ = users
    conversation = Conversation.objects.create(owner=owner, title="Purchase")

    response = respond_to_message(conversation=conversation, content="Buy this now and charge my wallet")

    assert response.proposed_action is None
    assert response.executed_action is None


def test_purchase_follow_up_keeps_context_and_records_budget(users):
    owner, _ = users
    conversation = Conversation.objects.create(owner=owner, title="NVMe purchase")

    respond_to_message(conversation=conversation, content="I would like to buy an NVMe")
    response = respond_to_message(conversation=conversation, content="around 50K BDT")

    conversation.refresh_from_db()
    assert conversation.intent == Conversation.Intent.PURCHASE
    assert conversation.requirements["budget"] == "50K BDT"
    assert "requirements" in response.content.lower()
    assert response.proposed_action is None


def test_purchase_fallback_extracts_need_phrase_and_budget(settings):
    settings.OLLAMA_ENABLED = False

    response = generate_response("I need a NVMe 1TB with a 50K BDT budget")

    assert response.intent == Conversation.Intent.PURCHASE
    assert response.requirements["item"].startswith("NVMe")
    assert response.requirements["budget"] == "50K BDT"
    assert response.content != "What would you like to buy?"


def test_follow_up_words_do_not_replace_the_active_intent(users):
    owner, _ = users
    conversation = Conversation.objects.create(owner=owner, title="Camera", intent=Conversation.Intent.PURCHASE)

    response = respond_to_message(conversation=conversation, content="My budget is 80K BDT")

    conversation.refresh_from_db()
    assert response.intent == Conversation.Intent.PURCHASE
    assert conversation.intent == Conversation.Intent.PURCHASE


def test_model_receives_recent_conversation_and_hides_premature_action(monkeypatch, settings, users):
    owner, _ = users
    conversation = Conversation.objects.create(owner=owner, title="Camera", intent=Conversation.Intent.PURCHASE)
    Message.objects.create(conversation=conversation, role=Message.Role.USER, content="I want to buy a camera")
    Message.objects.create(conversation=conversation, role=Message.Role.ASSISTANT, content="What will you use it for?")
    captured = {}

    def fake_generate(prompt):
        captured["prompt"] = prompt
        return '{"content":"Great — travel photography. What is your budget?","intent":"PURCHASE","requirements":{"use":"travel photography"},"proposed_action":"CREATE_PROPOSAL"}'

    settings.OLLAMA_ENABLED = True
    monkeypatch.setattr("apps.ai_gateway.ollama.generate", fake_generate)

    response = generate_response("Mostly travel photography", conversation)

    assert "I want to buy a camera" in captured["prompt"]
    assert "What will you use it for?" in captured["prompt"]
    assert response.requirements["use"] == "travel photography"
    assert response.proposed_action is None


def test_no_preference_advances_purchase_instead_of_repeating_question(monkeypatch, settings, users):
    owner, _ = users
    conversation = Conversation.objects.create(
        owner=owner,
        title="NVMe",
        intent=Conversation.Intent.PURCHASE,
        requirements={"item": "NVMe", "capacity": "1TB", "budget": "50K BDT"},
    )
    Message.objects.create(conversation=conversation, role=Message.Role.ASSISTANT, content="Do you have a brand preference?")

    settings.OLLAMA_ENABLED = True
    monkeypatch.setattr(
        "apps.ai_gateway.ollama.generate",
        lambda prompt: '{"content":"Do you have a specific brand preference?","intent":"PURCHASE","requirements":{},"proposed_action":null}',
    )

    response = generate_response("No, find me any under the budget", conversation)

    assert response.content == "Understood — no additional preference. I can research current options using the requirements you provided."
    assert response.proposed_action == "START_RESEARCH"


def test_assistant_stops_clarifying_after_two_questions(monkeypatch, settings, users):
    owner, _ = users
    conversation = Conversation.objects.create(
        owner=owner,
        title="Camera",
        intent=Conversation.Intent.PURCHASE,
        requirements={"item": "camera"},
    )
    Message.objects.create(conversation=conversation, role=Message.Role.ASSISTANT, content="What is your budget?")
    Message.objects.create(conversation=conversation, role=Message.Role.ASSISTANT, content="What will you use it for?")

    settings.OLLAMA_ENABLED = True
    monkeypatch.setattr(
        "apps.ai_gateway.ollama.generate",
        lambda prompt: '{"content":"Which brands do you prefer?","intent":"PURCHASE","requirements":{"use":"travel"},"proposed_action":null}',
    )

    response = generate_response("Travel photography", conversation)

    assert "?" not in response.content
    assert response.requirements["use"] == "travel"
    assert response.proposed_action == "START_RESEARCH"


def test_assistant_reply_contains_at_most_one_question(monkeypatch, settings):
    settings.OLLAMA_ENABLED = True
    monkeypatch.setattr(
        "apps.ai_gateway.ollama.generate",
        lambda prompt: '{"content":"What is your budget? Which brand do you prefer?","intent":"PURCHASE","requirements":{},"proposed_action":null}',
    )

    response = generate_response("I need a camera")

    assert response.content == "What is your budget?"
    assert response.proposed_action is None


def test_model_output_must_match_allowlisted_schema():
    response = parse_model_response(
        '{"content":"Review this exact proposal.","intent":"PURCHASE","requirements":{},"proposed_action":"CREATE_PROPOSAL"}'
    )
    assert response.intent == Conversation.Intent.PURCHASE

    with pytest.raises(ValueError):
        parse_model_response('{"content":"Paid","intent":"PURCHASE","executed_action":"TRANSFER"}')


def test_conversation_can_be_saved_as_evidence_pending_budget(client, users):
    owner, _ = users
    conversation = Conversation.objects.create(owner=owner, title="Website budget")
    Message.objects.create(conversation=conversation, role=Message.Role.USER, content="Estimate a company website")
    client.force_login(owner)

    response = client.post(reverse("assistant:save_budget", args=[conversation.pk]))

    estimate = owner.budget_estimates.get()
    assert response.url == reverse("budgets:detail", args=[estimate.pk])
    assert estimate.confidence == "INSUFFICIENT"
    assert estimate.low_estimate_minor is None

