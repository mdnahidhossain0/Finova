"""Progressive Web App: manifest, icons, service worker, offline page and head tags."""

import json
import re
import struct
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.contrib.staticfiles.storage import ManifestStaticFilesStorage
from django.core.files.base import ContentFile
from django.urls import reverse

from apps.core import pwa

pytestmark = pytest.mark.django_db

PASSWORD = "Correct-Horse-Battery-9"


@pytest.fixture
def user():
    return get_user_model().objects.create_user(
        email="pwa-member@example.test", password=PASSWORD, is_verified=True,
    )


def png_size(path):
    with open(path, "rb") as handle:
        header = handle.read(24)
    assert header[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", header[16:24])


def static_path(url):
    assert url.startswith("/static/")
    found = finders.find(url.removeprefix("/static/"))
    assert found, url
    return Path(found)


def test_manifest_is_installable(client):
    response = client.get("/manifest.webmanifest")
    assert response.status_code == 200
    assert response["Content-Type"] == "application/manifest+json"
    data = json.loads(response.content)
    assert data["name"] == "Finova"
    assert data["short_name"] == "Finova"
    assert data["display"] == "standalone"
    assert data["scope"] == "/"
    assert data["start_url"] == reverse("assistant:index")
    assert re.fullmatch(r"#[0-9a-f]{6}", data["theme_color"])
    assert re.fullmatch(r"#[0-9a-f]{6}", data["background_color"])
    purposes = {(icon["sizes"], icon["purpose"]) for icon in data["icons"]}
    assert {("192x192", "any"), ("512x512", "any"), ("192x192", "maskable"), ("512x512", "maskable")} <= purposes


def test_manifest_icons_exist_with_declared_sizes(client):
    data = json.loads(client.get("/manifest.webmanifest").content)
    for icon in data["icons"]:
        width, height = png_size(static_path(icon["src"]))
        assert f"{width}x{height}" == icon["sizes"]


def test_apple_touch_icon_and_favicons_exist():
    assert png_size(finders.find("images/pwa/apple-touch-icon.png")) == (180, 180)
    assert png_size(finders.find("images/pwa/favicon-32.png")) == (32, 32)
    assert png_size(finders.find("images/pwa/favicon-16.png")) == (16, 16)
    assert Path(finders.find("images/pwa/favicon.ico")).read_bytes()[:4] == b"\x00\x00\x01\x00"


def test_favicon_redirects_to_static_icon(client):
    response = client.get("/favicon.ico")
    assert response.status_code == 302
    assert response["Location"].endswith("images/pwa/favicon.ico")


def test_service_worker_served_from_root_and_revalidated(client):
    response = client.get("/sw.js")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/javascript")
    assert response["Cache-Control"] == "no-cache"
    body = response.content.decode()
    assert "{{" not in body and "{%" not in body
    assert 'const OFFLINE_URL = "/offline/";' in body
    assert 'const STATIC_PREFIX = "/static/";' in body


def test_service_worker_never_caches_private_routes(client):
    body = client.get("/sw.js").content.decode()
    never = re.search(r"const NEVER_CACHE = (\[.*?\]);", body).group(1)
    for prefix in ("/api/", "/web3/rpc/", "/media/", "/accounts/"):
        assert prefix in json.loads(never)
    # Responses marked no-store or private are never stored.
    assert 'includes("no-store")' in body and 'includes("private")' in body
    # Precache requests are made without cookies.
    assert 'credentials: "omit"' in body
    # Only GET requests to this origin are handled.
    assert 'request.method !== "GET"' in body


def test_service_worker_precache_holds_only_public_assets(client):
    body = client.get("/sw.js").content.decode()
    precache = json.loads(re.search(r"const PRECACHE = (\[.*?\]);", body).group(1))
    assert precache[0] == "/offline/"
    assert all(path == "/offline/" or path.startswith("/static/") for path in precache)


def test_service_worker_version_is_stable_and_tracks_asset_urls(client, monkeypatch):
    first = pwa._service_worker_context()["version"]
    assert first == pwa._service_worker_context()["version"]
    monkeypatch.setattr(pwa, "static", lambda path: "/static/" + path.replace(".", ".0123456789ab.", 1))
    changed = pwa._service_worker_context()
    assert changed["version"] != first
    assert "/static/js/offline.0123456789ab.js" in json.loads(changed["precache"])


def test_service_worker_recognises_whitenoise_hashed_names(client):
    body = client.get("/sw.js").content.decode()
    pattern = re.search(r"const HASHED_NAME = /(.*?)/;", body).group(1)
    hashed = ManifestStaticFilesStorage().hashed_name("css/app.css", ContentFile(b"body{}"))
    assert re.search(pattern, hashed)
    assert not re.search(pattern, "css/app.css")


def test_manifest_uses_storage_urls(client, monkeypatch):
    monkeypatch.setattr(pwa, "static", lambda path: "/static/" + path.replace(".png", ".abcdef123456.png"))
    data = json.loads(client.get("/manifest.webmanifest").content)
    assert all(icon["src"].endswith(".abcdef123456.png") for icon in data["icons"])


def test_offline_page_has_no_user_data(client, user):
    client.force_login(user)
    response = client.get("/offline/")
    assert response.status_code == 200
    body = response.content.decode()
    assert "You are offline" in body
    assert user.email not in body
    assert "csrfmiddlewaretoken" not in body
    assert "Sign out" not in body


def test_offline_page_is_cacheable_when_anonymous(client):
    response = client.get("/offline/")
    assert response["Cache-Control"] == "no-cache"
    assert "no-store" not in response["Cache-Control"]


def test_authenticated_pages_stay_no_store(client, user):
    client.force_login(user)
    assert client.get(reverse("dashboard"))["Cache-Control"] == "private, no-store"
    assert client.get(reverse("accounts:profile"))["Cache-Control"] == "no-store"


def test_head_has_pwa_tags(client):
    body = client.get(reverse("accounts:login")).content.decode()
    assert '<link rel="manifest" href="/manifest.webmanifest">' in body
    assert "viewport-fit=cover" in body
    assert 'name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)"' in body
    assert 'name="theme-color" content="#151e28" media="(prefers-color-scheme: dark)"' in body
    assert 'name="apple-mobile-web-app-capable" content="yes"' in body
    assert 'name="mobile-web-app-capable" content="yes"' in body
    assert 'name="apple-mobile-web-app-status-bar-style"' in body
    assert 'name="apple-mobile-web-app-title" content="Finova"' in body
    assert 'rel="apple-touch-icon" sizes="180x180"' in body
    assert "data-install-app hidden>Install<span class=\"install-app-long\"> app</span>" in body
    assert "app-tabbar" not in body


def test_workspace_has_tab_bar_and_dark_theme_color(client, user):
    client.force_login(user)
    body = client.get(reverse("dashboard")).content.decode()
    assert '<meta name="theme-color" content="#111d29">' in body
    assert 'class="app-tabbar"' in body
    assert reverse("wallet:send") in body


def test_csp_not_loosened_for_pwa(client):
    # worker-src falls back to script-src and manifest-src to default-src, both 'self'.
    for path in ("/sw.js", "/manifest.webmanifest", "/offline/", reverse("accounts:login")):
        csp = client.get(path)["Content-Security-Policy"]
        assert "default-src 'self';" in csp
        assert "script-src 'self';" in csp
        assert "unsafe-eval" not in csp
        assert "blob:" not in csp
        assert "worker-src" not in csp
        assert "manifest-src" not in csp
