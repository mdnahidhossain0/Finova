"""Progressive Web App endpoints: manifest, service worker and offline page.

Asset URLs go through ``static()`` so production (WhiteNoise hashed storage)
gets the hashed file names. The service worker version is derived from its
own source and the URLs it precaches, so any deploy that changes either one
makes browsers install the new worker.
"""

import hashlib
import json

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.template.loader import get_template
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.http import require_GET

APP_NAME = "Finova"
APP_DESCRIPTION = "AI-Powered Autonomous Wallet"
# Design tokens from static/css/app.css.
LIGHT_BACKGROUND = "#f4f6f8"
WORKSPACE_BAR = "#111d29"

ICONS = (
    ("images/pwa/icon-192.png", "192x192", "any"),
    ("images/pwa/icon-512.png", "512x512", "any"),
    ("images/pwa/icon-maskable-192.png", "192x192", "maskable"),
    ("images/pwa/icon-maskable-512.png", "512x512", "maskable"),
)

# Files the offline page needs. Nothing user-specific is ever precached.
OFFLINE_ASSETS = (
    "images/pwa/icon-192.png",
    "js/offline.js",
)


@require_GET
def manifest(request):
    data = {
        "id": "/",
        "name": APP_NAME,
        "short_name": APP_NAME,
        "description": APP_DESCRIPTION,
        "lang": "en",
        "dir": "ltr",
        "start_url": reverse("assistant:index"),
        "scope": "/",
        "display": "standalone",
        "background_color": LIGHT_BACKGROUND,
        "theme_color": WORKSPACE_BAR,
        "categories": ["finance"],
        "prefer_related_applications": False,
        "icons": [
            {"src": static(path), "sizes": sizes, "type": "image/png", "purpose": purpose}
            for path, sizes, purpose in ICONS
        ],
    }
    response = JsonResponse(data, content_type="application/manifest+json")
    response["Cache-Control"] = "no-cache"
    return response


def _service_worker_context():
    precache = [reverse("pwa_offline"), *(static(path) for path in OFFLINE_ASSETS)]
    source = get_template("pwa/sw.js").template.source
    digest = hashlib.sha256((source + json.dumps(precache)).encode()).hexdigest()[:12]
    return {
        "version": digest,
        "offline_url": json.dumps(reverse("pwa_offline")),
        "precache": json.dumps(precache),
        "static_prefix": json.dumps(settings.STATIC_URL),
    }


@require_GET
def service_worker(request):
    response = render(None, "pwa/sw.js", _service_worker_context(), content_type="text/javascript")
    # Browsers must always revalidate the worker script so deploys are noticed.
    response["Cache-Control"] = "no-cache"
    return response


@require_GET
def offline(request):
    # Deliberately has no user context: the service worker fetches it without
    # cookies and keeps it as the fallback shown when the network is down.
    response = render(None, "pwa/offline.html", {"app_name": APP_NAME})
    response["Cache-Control"] = "no-cache"
    return response


@require_GET
def favicon(request):
    return redirect(static("images/pwa/favicon.ico"))

