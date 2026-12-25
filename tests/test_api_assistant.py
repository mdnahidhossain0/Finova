"""Mobile API: assistant conversations, budgets, plans, shopping and AgentGuard tasks."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.agentguard.models import AgentTask, ConditionalPayment
from apps.assistant.models import Conversation, PartnerApp
from apps.audit.models import AuditEvent
from apps.shopping.models import CatalogItem, Proposal
from apps.wallet.models import WalletAccount

from .test_api import PASSWORD, api_for, make_user

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def owner():
    return make_user("api-owner@example.test", balance_minor=50_000, name="Owner Person")


@pytest.fixture
def worker():
    return make_user("api-worker@example.test", name="Worker Person")


def start_chat(api, content="I need a budget for a small website"):
    response = api.post("assistant/conversations/", {"content": content})
    assert response.status_code == 201, response.content
    return response.json()


# Assistant


def test_new_conversation_runs_the_assistant(owner):
    body = start_chat(api_for(owner))

    assert body["conversation"]["title"] == "I need a budget for a small website"
    roles = [message["role"] for message in body["messages"]]
    assert roles == ["USER", "ASSISTANT"]
    assert body["messages"][1]["content"]
    assert AuditEvent.objects.filter(actor=owner, action="assistant.message").exists()


def test_new_conversation_is_not_duplicated_on_resubmit(owner):
    api = api_for(owner)
    first = start_chat(api, "Compare two laptops")
    again = api.post("assistant/conversations/", {"content": "Compare two laptops"})

    assert again.status_code == 200
    assert again.json()["conversation"]["id"] == first["conversation"]["id"]
    assert Conversation.objects.filter(owner=owner).count() == 1


def test_empty_message_is_rejected_without_creating_a_chat(owner):
    response = api_for(owner).post("assistant/conversations/", {"content": "   "})
    assert response.status_code == 400 and "content" in response.json()["error"]["fields"]
    assert not Conversation.objects.filter(owner=owner).exists()


def test_send_rename_star_and_list(owner):
    api = api_for(owner)
    chat_id = start_chat(api)["conversation"]["id"]

    sent = api.post(f"assistant/conversations/{chat_id}/messages/", {"content": "Keep it under 500 USD"})
    renamed = api.send("patch", f"assistant/conversations/{chat_id}/", {"title": "  Website   budget "})
    starred = api.send("patch", f"assistant/conversations/{chat_id}/", {"starred": True})

    assert sent.status_code == 201 and len(sent.json()["messages"]) == 4
    assert renamed.json()["conversation"]["title"] == "Website budget"
    assert starred.json()["conversation"]["starred"] is True
    assert [item["id"] for item in api.get("assistant/conversations/", starred="1").json()["results"]] == [chat_id]
    assert api.get("assistant/conversations/", starred="0").json()["results"] == []
    bad = api.send("patch", f"assistant/conversations/{chat_id}/", {"title": "   "})
    assert bad.status_code == 400


def test_delete_message_and_conversation(owner):
    api = api_for(owner)
    body = start_chat(api)
    chat_id = body["conversation"]["id"]
    message_id = body["messages"][1]["id"]

    after = api.send("delete", f"assistant/conversations/{chat_id}/messages/{message_id}/").json()
    assert next(item for item in after["messages"] if item["id"] == message_id)["deleted"] is True

    assert api.send("delete", f"assistant/conversations/{chat_id}/").json() == {"deleted": True}
    assert api.get(f"assistant/conversations/{chat_id}/").status_code == 404
    assert api.get("assistant/conversations/").json()["total"] == 0


def test_conversations_are_owner_scoped(owner, worker):
    chat_id = start_chat(api_for(owner))["conversation"]["id"]
    other = api_for(worker)

    assert other.get(f"assistant/conversations/{chat_id}/").status_code == 404
    assert other.send("patch", f"assistant/conversations/{chat_id}/", {"title": "Mine"}).status_code == 404
    assert other.send("delete", f"assistant/conversations/{chat_id}/").status_code == 404
    assert other.post(f"assistant/conversations/{chat_id}/save-budget/").status_code == 404


def test_research_reports_when_not_configured(owner):
    api = api_for(owner)
    chat_id = start_chat(api)["conversation"]["id"]
    response = api.post(f"assistant/conversations/{chat_id}/research/")
    assert response.status_code == 400 and "not connected" in response.json()["error"]["message"]


def test_kyc_enforcement_blocks_assistant_writes(settings, owner):
    settings.KYC_ENFORCEMENT_ENABLED = True
    api = api_for(owner)
    response = api.post("assistant/conversations/", {"content": "Hello"})
    assert response.status_code == 403 and response.json()["error"]["code"] == "kyc_required"
    assert api.get("assistant/conversations/").status_code == 200


# Budgets and plans


def test_save_budget_and_plan_from_a_conversation(owner, worker):
    api = api_for(owner)
    chat_id = start_chat(api)["conversation"]["id"]

    budget = api.post(f"assistant/conversations/{chat_id}/save-budget/").json()["budget"]
    plan = api.post(f"assistant/conversations/{chat_id}/save-plan/").json()["plan"]

    assert budget["confidence"] == "INSUFFICIENT" and budget["typical"] is None
    detail = api.get(f"budgets/{budget['id']}/").json()["budget"]
    assert detail["scope_summary"] == "I need a budget for a small website" and detail["assumptions"]
    assert api.get("budgets/").json()["total"] == 1
    assert api.get(f"plans/{plan['id']}/").json()["plan"]["next_actions"]
    assert api.get("plans/").json()["total"] == 1
    other = api_for(worker)
    assert other.get(f"budgets/{budget['id']}/").status_code == 404
    assert other.get(f"plans/{plan['id']}/").status_code == 404


# Shopping and partner apps


@pytest.fixture
def catalog():
    return CatalogItem.objects.create(
        sku="MOB-1", seller="Demo Store", title="Travel Mug", variant="Blue", price_minor=1_250, currency="USD", observed_at=timezone.now(),
    )


def test_partner_apps_list_their_products(owner, catalog):
    PartnerApp.objects.create(name="Demo Store", slug="demo-store", description="Mugs", catalog_seller="Demo Store", status=PartnerApp.Status.ACTIVE)
    PartnerApp.objects.create(name="Hidden", slug="hidden", description="Draft", catalog_seller="Nobody")
    api = api_for(owner)

    assert [item["slug"] for item in api.get("assistant/apps/").json()["results"]] == ["demo-store"]
    products = api.get("assistant/apps/demo-store/").json()["products"]
    assert products[0]["title"] == "Travel Mug" and products[0]["price"]["display"] == "12.50"
    assert api.get("assistant/apps/hidden/").status_code == 404


def test_search_propose_and_approve_exact_terms(owner, worker, catalog):
    api = api_for(owner)
    found = api.get("shopping/search/", query="mug").json()["results"]
    assert [item["sku"] for item in found] == ["MOB-1"]

    proposal = api.post(f"shopping/items/{catalog.pk}/proposal/", {"quantity": 2}).json()["proposal"]
    assert proposal["total"]["minor"] == 2_500 and proposal["status"] == "PENDING"
    assert proposal["checkout_available"] is False

    tampered = api.post(f"shopping/proposals/{proposal['id']}/approve/", {"fingerprint": "0" * 64})
    assert tampered.status_code == 400
    assert api_for(worker).post(f"shopping/proposals/{proposal['id']}/approve/", {"fingerprint": proposal["fingerprint"]}).status_code == 404

    approved = api.post(f"shopping/proposals/{proposal['id']}/approve/", {"fingerprint": proposal["fingerprint"]})
    assert approved.json()["proposal"]["status"] == "APPROVED"
    assert Proposal.objects.get(pk=proposal["id"]).status == "APPROVED"
    assert api.get("shopping/proposals/").json()["total"] == 1


def test_proposal_quantity_is_validated(owner, catalog):
    response = api_for(owner).post(f"shopping/items/{catalog.pk}/proposal/", {"quantity": 500})
    assert response.status_code == 400 and "quantity" in response.json()["error"]["fields"]


# Tasks


def create_task(api, worker, budget="100.00"):
    deadline = (timezone.now() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M")
    response = api.post("tasks/", {
        "worker_key": worker.profile.transfer_key,
        "title": "Write product copy",
        "deadline": deadline,
        "budget": budget,
        "allowed_tools": "docs.write",
        "allowed_actions": "deliver",
        "acceptance_criteria": "Three paragraphs\nNo typos",
    })
    assert response.status_code == 201, response.content
    return response.json()


def test_task_lifecycle_with_password_for_money(owner, worker):
    owner_api = api_for(owner)
    worker_api = api_for(worker)
    created = create_task(owner_api, worker)
    task_id = created["task"]["id"]
    assert created["task"]["role"] == "OWNER" and created["policy"]["budget"]["minor"] == 10_000
    assert [item["description"] for item in created["criteria"]] == ["Three paragraphs", "No typos"]
    assert worker_api.get("tasks/", role="worker").json()["results"][0]["role"] == "WORKER"

    over = owner_api.post(f"tasks/{task_id}/fund/", {"amount": "150.00", "password": PASSWORD})
    assert over.status_code == 400
    wrong = owner_api.post(f"tasks/{task_id}/fund/", {"amount": "40.00", "password": "wrong"})
    assert wrong.status_code == 403 and wrong.json()["error"]["code"] == "invalid_password"
    funded = owner_api.post(f"tasks/{task_id}/fund/", {"amount": "40.00", "password": PASSWORD}).json()
    assert funded["payment"]["status"] == "FUNDED"
    assert WalletAccount.objects.get(owner=owner, currency="USDT").reserved_minor == 4_000

    assert owner_api.post(f"tasks/{task_id}/submit/", {"text": "Not mine"}).status_code == 403
    submitted = worker_api.post(f"tasks/{task_id}/submit/", {"text": "Here is the copy."})
    assert submitted.status_code == 201 and submitted.json()["task"]["status"] == "SUBMITTED"

    early = owner_api.post(f"tasks/{task_id}/release/", {"password": PASSWORD})
    assert early.status_code == 403

    assert worker_api.post(f"tasks/{task_id}/verify/", {"verdict": "PASS", "notes": "Self check"}).status_code == 403
    verified = owner_api.post(f"tasks/{task_id}/verify/", {"verdict": "PASS", "notes": "Looks right"}).json()
    assert verified["task"]["status"] == "VERIFIED" and verified["can"]["release"] is True

    assert owner_api.post(f"tasks/{task_id}/release/", {"password": "wrong"}).status_code == 403
    released = owner_api.post(f"tasks/{task_id}/release/", {"password": PASSWORD}).json()
    assert released["task"]["status"] == "COMPLETED" and released["payment"]["status"] == "RELEASED"
    assert WalletAccount.objects.get(owner=worker, currency="USDT").balance_minor == 4_000
    owner_wallet = WalletAccount.objects.get(owner=owner, currency="USDT")
    assert (owner_wallet.balance_minor, owner_wallet.reserved_minor) == (46_000, 0)


def test_task_dispute_freezes_payment(owner, worker):
    owner_api = api_for(owner)
    task_id = create_task(owner_api, worker)["task"]["id"]
    owner_api.post(f"tasks/{task_id}/fund/", {"amount": "10.00", "password": PASSWORD})

    disputed = api_for(worker).post(f"tasks/{task_id}/dispute/", {"reason": "Requirements changed"}).json()

    assert disputed["task"]["status"] == "DISPUTED" and disputed["payment"]["status"] == "DISPUTED"
    assert ConditionalPayment.objects.get(task_id=task_id).dispute_reason == "Requirements changed"


def test_task_creation_rules(owner, worker):
    api = api_for(owner)
    self_task = api.post("tasks/", {
        "worker_key": owner.profile.transfer_key, "title": "x", "deadline": "2030-01-01T10:00",
        "budget": "1.00", "allowed_tools": "a", "allowed_actions": "b", "acceptance_criteria": "c",
    })
    assert self_task.status_code == 400 and "worker_key" in self_task.json()["error"]["fields"]
    missing = api.post("tasks/", {"worker_key": worker.profile.transfer_key})
    assert missing.status_code == 400 and "acceptance_criteria" in missing.json()["error"]["fields"]
    assert not AgentTask.objects.exists()


def test_tasks_are_party_scoped(owner, worker):
    task_id = create_task(api_for(owner), worker)["task"]["id"]
    outsider = api_for(make_user("api-task-outsider@example.test"))
    assert outsider.get(f"tasks/{task_id}/").status_code == 404
    assert outsider.post(f"tasks/{task_id}/dispute/", {"reason": "x"}).status_code == 404
    assert outsider.get("tasks/").json()["total"] == 0
