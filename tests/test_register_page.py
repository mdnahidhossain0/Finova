import re

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse


pytestmark = pytest.mark.django_db

PASSWORD = "Correct-Horse-Battery-9"


def form_data(**overrides):
    data = {"name": "Nadia Rahman", "email": "new@example.com", "password1": PASSWORD, "password2": PASSWORD}
    data.update(overrides)
    return data


def test_register_page_uses_the_animated_auth_layout(client):
    html = client.get(reverse("accounts:register")).content.decode()

    assert "Create your account" in html
    assert "login-backdrop" in html and "data-login-avatar" in html
    assert 'class="card form-card auth-card login-card" aria-labelledby="auth-heading"' in html
    assert "data-auth-form" in html
    assert "js/login.js" in html and "css/login.css" in html
    assert f'href="{reverse("accounts:login")}"' in html
    assert "csrfmiddlewaretoken" in html


def test_register_page_renders_every_field_with_labels(client):
    html = client.get(reverse("accounts:register")).content.decode()

    for name, label in (("name", "Name"), ("email", "Email address"), ("password1", "Password"), ("password2", "Password confirmation")):
        assert f'name="{name}"' in html
        assert f'<label for="id_{name}">{label}</label>' in html
    assert re.search(r'<input[^>]*name="name"[^>]*autofocus', html)
    assert not re.search(r'<input[^>]*name="email"[^>]*autofocus', html)
    assert html.count('autocomplete="new-password"') == 2
    assert 'id="id_password1_helptext"' in html


def test_both_password_fields_get_labelled_toggles(client):
    html = client.get(reverse("accounts:register")).content.decode()
    toggles = re.findall(r"<button[^>]*data-password-toggle[^>]*>", html)

    assert len(toggles) == 2
    assert 'aria-controls="id_password1"' in toggles[0] and 'aria-label="Show password"' in toggles[0]
    assert 'aria-controls="id_password2"' in toggles[1] and 'aria-label="Show password confirmation"' in toggles[1]
    assert 'data-hide-label="Hide password confirmation"' in toggles[1]
    assert all('type="button"' in tag and " hidden" in tag for tag in toggles)
    assert html.count("data-password-wrap") == 2


def test_register_page_keeps_strict_csp_and_self_hosted_scripts(client):
    response = client.get(reverse("accounts:register"))
    html = response.content.decode()
    policy = response["Content-Security-Policy"]

    assert "script-src 'self';" in policy
    for relaxed in ("unsafe-eval", "unpkg.com", "spline.design"):
        assert relaxed not in policy
    scripts = re.findall(r"<script\b[^>]*>", html)
    assert scripts and all('src="/static/' in tag for tag in scripts)
    assert not re.search(r"<[a-z][^>]*\son[a-z]+=", html)


def test_bad_registration_shows_field_errors_without_echoing_passwords(client):
    response = client.post(reverse("accounts:register"), form_data(password1="short", password2="different"))
    html = response.content.decode()

    assert response.status_code == 200
    assert not get_user_model().objects.filter(email="new@example.com").exists()
    assert "The two password fields didn’t match." in html
    assert html.count("has-error") >= 1
    assert 'aria-invalid="true"' in html
    assert 'value="Nadia Rahman"' in html
    assert "short" not in re.findall(r'value="([^"]*)"', html)
    assert "different" not in html


def test_short_password_and_duplicate_email_are_reported(client):
    html = client.post(reverse("accounts:register"), form_data(password1="Short-1", password2="Short-1")).content.decode()
    assert "This password is too short." in html

    get_user_model().objects.create_user(email="taken@example.com", password=PASSWORD)
    html = client.post(reverse("accounts:register"), form_data(email="taken@example.com")).content.decode()
    assert "An account with this email already exists." in html


def test_valid_registration_signs_in_and_redirects_home(client):
    response = client.post(reverse("accounts:register"), form_data())

    assert response.status_code == 302
    assert response["Location"] == reverse("home")
    assert response.wsgi_request.user.is_authenticated
    assert get_user_model().objects.get(email="new@example.com").profile.display_name == "Nadia Rahman"


@override_settings(RATE_LIMIT_ENABLED=True)
def test_registration_is_still_rate_limited(client):
    for index in range(5):
        client.post(reverse("accounts:register"), form_data(email=f"limit{index}@example.com", password2="mismatch"))
    response = client.post(reverse("accounts:register"), form_data(email="limit-final@example.com"))

    assert response.status_code == 429
