import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.budgets.models import BudgetEstimate, ProjectPlan
from apps.budgets.services import duplicate_estimate


pytestmark = pytest.mark.django_db


@pytest.fixture
def user():
    return get_user_model().objects.create_user(
        email="budget@example.com", password="Budget-pass-9", is_verified=True
    )


def test_estimate_allows_unknown_ranges_and_preserves_prior_version(user):
    estimate = BudgetEstimate.objects.create(
        owner=user,
        title="Physical sign",
        scope_summary="Illuminated storefront sign",
        currency="USD",
        confidence=BudgetEstimate.Confidence.INSUFFICIENT,
    )

    duplicate = duplicate_estimate(estimate=estimate, owner=user)

    assert duplicate.pk != estimate.pk
    assert duplicate.version == 2
    assert duplicate.low_estimate_minor is None
    assert duplicate.parent == estimate


def test_budget_and_plan_lists_are_owner_scoped(client, user):
    other = get_user_model().objects.create_user(email="other-budget@example.com", password="Budget-pass-9")
    BudgetEstimate.objects.create(owner=user, title="Mine", scope_summary="Mine", currency="USD")
    BudgetEstimate.objects.create(owner=other, title="Hidden", scope_summary="Hidden", currency="USD")
    ProjectPlan.objects.create(owner=user, title="My plan", summary="Visible")
    ProjectPlan.objects.create(owner=other, title="Hidden plan", summary="Hidden")

    client.force_login(user)
    budgets = client.get(reverse("budgets:index"))
    plans = client.get(reverse("budgets:plans"))

    assert b"Mine" in budgets.content and b"Hidden" not in budgets.content
    assert b"My plan" in plans.content and b"Hidden plan" not in plans.content

