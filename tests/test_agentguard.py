from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.agentguard.models import AgentTask, TaskPolicyVersion, VerificationRun
from apps.agentguard.services import authorize_intent, fund_payment, open_dispute, release_payment
from apps.wallet.models import WalletAccount
from apps.wallet.services import ensure_wallets


pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def task_data():
    users = get_user_model()
    owner = users.objects.create_user(email="owner@example.com", password="test", is_verified=True)
    worker = users.objects.create_user(email="worker@example.com", password="test", is_verified=True)
    ensure_wallets(owner)
    ensure_wallets(worker)
    payer = WalletAccount.objects.get(owner=owner, currency="USDT")
    payer.balance_minor = 10_000
    payer.save(update_fields=["balance_minor"])
    task = AgentTask.objects.create(owner=owner, worker=worker, title="Research", deadline=timezone.now() + timedelta(days=1))
    policy = TaskPolicyVersion.objects.create(
        task=task,
        version=1,
        max_spend_minor=3_000,
        currency="USDT",
        allowed_tools=["catalog.search"],
        allowed_actions=["purchase"],
        allowed_recipient_ids=[str(worker.id)],
    )
    return owner, worker, task, policy


def test_policy_blocks_budget_overrun(task_data):
    owner, worker, task, policy = task_data
    authorize_intent(task=task, policy=policy, action_type="purchase", tool="catalog.search", recipient=worker, amount_minor=2_000, currency="USDT", parameters={}, idempotency_key="a")
    with pytest.raises(PermissionDenied, match="budget"):
        authorize_intent(task=task, policy=policy, action_type="purchase", tool="catalog.search", recipient=worker, amount_minor=1_001, currency="USDT", parameters={}, idempotency_key="b")


def test_payment_requires_verification_and_dispute_freezes_release(task_data):
    owner, worker, task, policy = task_data
    payment = fund_payment(task=task, amount_minor=2_000, currency="USDT", idempotency_key="hold")
    with pytest.raises(PermissionDenied, match="verification"):
        release_payment(payment=payment, actor=owner, idempotency_key="release")
    VerificationRun.objects.create(task=task, verdict="PASS", required_checks_passed=True)
    open_dispute(payment=payment, actor=worker, reason="Missing evidence")
    with pytest.raises(Exception, match="eligible"):
        release_payment(payment=payment, actor=owner, idempotency_key="release")
