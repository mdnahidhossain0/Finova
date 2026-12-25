from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from apps.agentguard.models import AgentTask, ConditionalPayment, TaskArtifact, VerificationRun
from apps.wallet.models import WalletAccount
from apps.wallet.services import ensure_wallets


pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def parties():
    model = get_user_model()
    owner = model.objects.create_user(email="owner-ui@example.com", password="Task-pass-9", is_verified=True)
    worker = model.objects.create_user(email="worker-ui@example.com", password="Task-pass-9", is_verified=True)
    ensure_wallets(owner)
    ensure_wallets(worker)
    account = WalletAccount.objects.get(owner=owner, currency="USDT")
    account.balance_minor = 20_000
    account.save(update_fields=["balance_minor"])
    return owner, worker


def test_task_artifact_verification_and_release_flow(client, parties):
    owner, worker = parties
    client.force_login(owner)
    response = client.post(
        reverse("agentguard:create"),
        {
            "worker_key": worker.profile.transfer_key,
            "title": "Research payment controls",
            "deadline": (timezone.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M"),
            "budget": "50.00",
            "currency": "USDT",
            "allowed_tools": "catalog.search",
            "allowed_actions": "purchase",
            "acceptance_criteria": "Contains findings\nContains recommendations",
        },
    )
    task = AgentTask.objects.get(owner=owner)
    assert response.url == reverse("agentguard:detail", args=[task.pk])

    response = client.get(response.url)
    assert owner.email.encode() not in response.content
    assert worker.email.encode() not in response.content
    assert worker.profile.transfer_key.encode() in response.content

    client.force_login(worker)
    response = client.post(reverse("agentguard:submit", args=[task.pk]), {"text": "Findings and recommendations"})
    assert response.status_code == 302
    assert TaskArtifact.objects.filter(task=task, submitted_by=worker).exists()

    client.force_login(owner)
    client.post(reverse("agentguard:verify", args=[task.pk]), {"verdict": "PASS", "notes": "All required checks pass"})
    client.post(reverse("agentguard:fund", args=[task.pk]), {"amount": "50.00", "password": "Task-pass-9"})
    client.post(reverse("agentguard:release", args=[task.pk]), {"password": "Task-pass-9"})

    assert VerificationRun.objects.filter(task=task, verdict="PASS").exists()
    assert ConditionalPayment.objects.get(task=task).status == ConditionalPayment.Status.RELEASED

