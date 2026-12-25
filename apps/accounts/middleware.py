from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse

from .models import IdentityVerification


class KYCRequiredMiddleware:
    EXEMPT_PREFIXES = (
        "/accounts/profile/",
        "/accounts/kyc/",
        "/accounts/settings/",
        "/accounts/delete/",
        "/accounts/logout/",
        "/accounts/verify/",
        "/accounts/password-reset/",
        "/accounts/reset/",
        "/admin/",
        "/health/",
        "/web3/rpc/",
        "/static/",
        "/media/",
    )

    # Mobile API paths that stay usable before KYC approval, matching the web list above.
    API_EXEMPT_PREFIXES = (
        "/api/v1/auth/",
        "/api/v1/me/",
        "/api/v1/kyc/",
        "/api/v1/meta/",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if (
            settings.KYC_ENFORCEMENT_ENABLED
            and user.is_authenticated
            and not user.is_staff
            and request.method not in ("GET", "HEAD", "OPTIONS")
            and not request.path.startswith(self.EXEMPT_PREFIXES)
            and not request.path.startswith(self.API_EXEMPT_PREFIXES)
        ):
            approved = IdentityVerification.objects.filter(
                user=user,
                status=IdentityVerification.Status.APPROVED,
            ).exists()
            if not approved:
                if request.path.startswith("/api/"):
                    return JsonResponse(
                        {"error": {"code": "kyc_required", "message": "Identity verification approval is required before this action."}},
                        status=403,
                    )
                return redirect(f"{reverse('accounts:kyc')}?required=activity")
        return self.get_response(request)
