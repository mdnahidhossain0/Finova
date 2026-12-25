from django.conf import settings
from django.shortcuts import render
from django.urls import reverse


def bad_request(request, exception=None):
    return render(request, "errors/status.html", {"title": "Invalid request", "message": "Check the information you entered and try again."}, status=400)


def permission_denied(request, exception=None):
    return render(request, "errors/status.html", {"title": "Action unavailable", "message": "Your account does not have access to this action."}, status=403)


def csrf_failure(request, reason=""):
    message = "Your form session expired or could not be verified. Refresh the page before submitting again."
    if settings.DEBUG and "null does not match any trusted origins" in reason:
        register_url = request.build_absolute_uri(reverse("accounts:register"))
        message = (
            "This browser context has an opaque origin, which is blocked by CSRF protection. "
            f"Open the registration page directly in a normal browser tab: {register_url}"
        )
    return render(request, "errors/status.html", {"title": "Refresh and try again", "message": message}, status=403)


def not_found(request, exception=None):
    return render(request, "errors/status.html", {"title": "Page not found", "message": "This page is unavailable or does not belong to your account."}, status=404)


def server_error(request):
    return render(request, "errors/server.html", status=500)
