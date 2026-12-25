import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.urls import reverse


pytestmark = pytest.mark.django_db


def test_register_creates_unverified_user_and_sends_verification(client):
    response = client.post(
        reverse("accounts:register"),
        {
            "name": "Nadia Rahman",
            "email": "user@example.com",
            "password1": "Correct-Horse-Battery-9",
            "password2": "Correct-Horse-Battery-9",
        },
    )

    user = get_user_model().objects.get(email="user@example.com")
    assert response.status_code == 302
    assert user.is_verified is False
    assert user.profile.display_name == "Nadia Rahman"
    assert user.profile.transfer_key.startswith("AW-")
    assert len(mail.outbox) == 1
    assert "/accounts/verify/" in mail.outbox[0].body


def test_verification_link_marks_user_verified(client):
    user = get_user_model().objects.create_user(
        email="user@example.com",
        password="Correct-Horse-Battery-9",
    )
    client.force_login(user)

    assert client.get(reverse("accounts:send_verification")).status_code == 405
    response = client.post(reverse("accounts:send_verification"))
    assert response.status_code == 302
    verification_url = mail.outbox[0].body.splitlines()[-1]

    response = client.get(verification_url)
    user.refresh_from_db()
    assert response.status_code == 302
    assert user.is_verified is True


def test_email_login_works(client):
    get_user_model().objects.create_user(
        email="user@example.com",
        password="Correct-Horse-Battery-9",
        is_verified=True,
    )

    response = client.post(
        reverse("accounts:login"),
        {"username": "user@example.com", "password": "Correct-Horse-Battery-9"},
    )
    assert response.status_code == 302
    assert response.wsgi_request.user.is_authenticated


def test_profile_page_shows_name_and_transfer_key_but_hides_email(client):
    user = get_user_model().objects.create_user(
        email="private@example.com",
        password="Correct-Horse-Battery-9",
        is_verified=True,
    )
    user.profile.display_name = "Private Person"
    user.profile.save(update_fields=("display_name",))
    client.force_login(user)

    response = client.get(reverse("accounts:profile"))

    assert response.status_code == 200
    assert b"Private Person" in response.content
    assert user.profile.transfer_key.encode() in response.content
    assert b"private@example.com" not in response.content
