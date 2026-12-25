from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from apps.money_requests.models import MoneyRequest


pytestmark = pytest.mark.django_db


@pytest.fixture
def user():
    return get_user_model().objects.create_user(
        email="member@example.com",
        password="Correct-Horse-Battery-9",
        is_verified=True,
    )


def test_dashboard_requires_login_and_shows_wallet_overview(client, user):
    response = client.get(reverse("dashboard"))
    assert response.status_code == 302

    client.force_login(user)
    response = client.get(reverse("dashboard"))
    assert response.status_code == 200
    assert b"Wallet Overview" in response.content
    assert b"USDT balance" in response.content
    assert reverse("wallet:send").encode() in response.content
    assert reverse("money_requests:receive").encode() in response.content
    assert reverse("wallet:ledger").encode() in response.content
    assert b"AgentGuard tasks" not in response.content


def test_dashboard_shows_only_five_recent_owned_requests(client, user):
    model = get_user_model()
    payer = model.objects.create_user(email="payer@example.com", password="Request-pass-9", is_verified=True)
    outsider = model.objects.create_user(email="outsider@example.com", password="Request-pass-9", is_verified=True)
    for number in range(6):
        MoneyRequest.objects.create(
            requester=user,
            payer=payer,
            amount_minor=number + 1,
            currency="USD",
            note=f"owned-{number}",
            expires_at=timezone.now() + timedelta(days=7),
        )
    MoneyRequest.objects.create(
        requester=payer,
        payer=outsider,
        amount_minor=99,
        currency="USD",
        note="not-owned",
        expires_at=timezone.now() + timedelta(days=7),
    )

    client.force_login(user)
    response = client.get(reverse("dashboard"))

    assert b"owned-5" in response.content
    assert b"owned-0" not in response.content
    assert b"not-owned" not in response.content


def test_sidebar_consolidates_finance_navigation(client, user):
    client.force_login(user)
    response = client.get(reverse("dashboard"))

    assert response.content.count(b">Wallet Overview</a>") == 1
    assert b">Overview</a>" not in response.content
    assert b">Wallet</a>" not in response.content
    assert b">Money requests</a>" not in response.content


def test_assistant_replaces_budget_plan_task_and_shopping_menu_items(client, user):
    client.force_login(user)
    dashboard = client.get(reverse("dashboard")).content.decode()
    assistant = client.get(reverse("assistant:index")).content.decode()

    for label in ("Budgets", "Plans", "Tasks", "Shopping"):
        assert f">{label}</a>" not in dashboard
        assert f"<strong>{label}</strong>" in assistant
    for name in ("budgets:index", "budgets:plans", "agentguard:index", "shopping:search"):
        url = reverse(name)
        assert f'href="{url}"' in assistant
        page = client.get(url)
        assert page.status_code == 200
        assert f'href="{reverse("assistant:index")}"' in page.content.decode()


def test_profile_settings_create_and_update_profile(client, user):
    client.force_login(user)
    response = client.post(
        reverse("accounts:settings"),
        {
            "display_name": "Sheikh Raj",
            "country": "BD",
            "timezone": "Asia/Dhaka",
        },
    )

    assert response.status_code == 302
    user.refresh_from_db()
    assert user.profile.display_name == "Sheikh Raj"
    assert user.profile.country == "BD"
