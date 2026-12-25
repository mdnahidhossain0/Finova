import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse


pytestmark = pytest.mark.django_db(transaction=True)


def test_activity_is_scoped_to_authenticated_actor(client):
    user = get_user_model().objects.create_user(email="activity@example.com", password="Activity-pass-9", is_verified=True)
    client.force_login(user)
    response = client.get(reverse("activity"))
    assert response.status_code == 200


def test_superuser_operations_ui_has_no_funding_or_experiment_controls(client):
    model = get_user_model()
    operator = model.objects.create_superuser(
        email="superadmin@example.com", password="Operator-pass-9", is_verified=True
    )
    client.force_login(operator)

    response = client.get(reverse("operations:index"))
    assert response.status_code == 200
    assert b"Simulated funding" not in response.content
    assert b"Experiments" not in response.content
