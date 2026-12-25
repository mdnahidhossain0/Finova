import re

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse


pytestmark = pytest.mark.django_db

PASSWORD = "Correct-Horse-Battery-9"


def static_text(relative_path):
    return (settings.BASE_DIR / "static" / relative_path).read_text()


@pytest.fixture
def account():
    return get_user_model().objects.create_user(email="login@example.com", password=PASSWORD, is_verified=True)


def test_login_page_is_finova_branded_and_labels_email(client):
    html = client.get(reverse("accounts:login")).content.decode()

    assert "Sign in to Finova" in html
    assert "NeuroCampus" not in html
    assert "Nahid" not in html
    assert '<label for="id_username">Email address</label>' in html
    assert 'placeholder="you@example.com"' in html
    assert 'autocomplete="username"' in html
    assert 'autocomplete="current-password"' in html


def test_login_page_keeps_form_contract_and_links(client):
    html = client.get(reverse("accounts:login")).content.decode()

    assert "csrfmiddlewaretoken" in html
    assert 'name="username"' in html and 'id="id_username"' in html
    assert 'name="password"' in html and 'id="id_password"' in html
    assert f'href="{reverse("accounts:password_reset")}"' in html
    assert f'href="{reverse("accounts:register")}"' in html


def test_password_toggle_is_labelled_and_needs_script_to_appear(client):
    html = client.get(reverse("accounts:login")).content.decode()
    toggle = re.search(r"<button[^>]*data-password-toggle[^>]*>", html).group(0)

    assert 'type="button"' in toggle
    assert 'aria-label="Show password"' in toggle
    assert 'aria-controls="id_password"' in toggle
    assert " hidden" in toggle


def test_login_page_uses_only_self_hosted_scripts_under_strict_csp(client):
    response = client.get(reverse("accounts:login"))
    html = response.content.decode()
    policy = response["Content-Security-Policy"]

    assert "script-src 'self';" in policy
    assert "connect-src 'self';" in policy
    for relaxed in ("unsafe-eval", "unpkg.com", "spline.design"):
        assert relaxed not in policy
    assert "js/login.js" in html and "css/login.css" in html
    scripts = re.findall(r"<script\b[^>]*>", html)
    assert scripts and all('src="/static/' in tag for tag in scripts)
    assert not re.search(r"<[a-z][^>]*\son[a-z]+=", html)
    for host in ("cdnjs", "codepen", "unpkg", "spline"):
        assert host not in html


def test_wrong_password_shows_error_without_echoing_it(client, account):
    response = client.post(
        reverse("accounts:login"), {"username": account.email, "password": "Wrong-Password-1"}
    )
    html = response.content.decode()

    assert response.status_code == 200
    assert not response.wsgi_request.user.is_authenticated
    assert 'class="form-errors" role="alert"' in html
    assert "correct email address and password" in html
    assert "Wrong-Password-1" not in html
    assert f'value="{account.email}"' in html


def test_missing_password_shows_field_error(client, account):
    html = client.post(reverse("accounts:login"), {"username": account.email}).content.decode()

    assert "has-error" in html
    assert "This field is required." in html
    assert 'aria-invalid="true"' in html


def test_login_honours_safe_next_and_ignores_external_next(client, account):
    data = {"username": account.email, "password": PASSWORD}

    response = client.post(f'{reverse("accounts:login")}?next=/accounts/profile/', data)
    assert response.status_code == 302
    assert response["Location"] == "/accounts/profile/"

    client.logout()
    response = client.post(f'{reverse("accounts:login")}?next=https://evil.example/', data)
    assert response.status_code == 302
    assert response["Location"] == settings.LOGIN_REDIRECT_URL


def test_login_script_never_reads_the_password_value():
    script = static_text("js/login.js")

    # Only watched text and email fields are read, and password wrappers are excluded from them.
    assert set(re.findall(r"(\w+)\.(?:value|selectionStart|selectionEnd|textLength)\b", script)) == {"field"}
    assert '!input.closest(WRAP)' in script
    assert 'input.type === "text" || input.type === "email"' in script
    assert not re.search(r"password\w*\s*\[", script, re.IGNORECASE)
    assert "FormData" not in script
    assert not re.search(r"https?://|import\s|gsap|TweenMax", script, re.IGNORECASE)


def test_login_styles_respect_reduced_motion_and_stay_self_hosted():
    styles = static_text("css/login.css")

    assert "@media (prefers-reduced-motion: reduce)" in styles
    assert "http" not in styles
