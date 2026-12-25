"""
URL configuration for AgentWallet.

Routes are registered here as each phase delivers new apps.
"""

from django.contrib import admin
from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

from apps.core import pwa
from apps.core.views import activity, dashboard, health_check, home

handler400 = "security.error_views.bad_request"
handler403 = "security.error_views.permission_denied"
handler404 = "security.error_views.not_found"
handler500 = "security.error_views.server_error"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", home, name="home"),
    path("dashboard/", dashboard, name="dashboard"),
    path("activity/", activity, name="activity"),
    path("operations/", include("apps.core.operations_urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("", include("apps.wallet.urls")),
    path("", include("apps.money_requests.urls")),
    path("", include("apps.shopping.urls")),
    path("", include("apps.agentguard.urls")),
    path("", include("apps.connectors.urls")),
    path("", include("apps.agent.urls")),
    path("", include("apps.assistant.urls")),
    path("", include("apps.budgets.urls")),
    path("", include("apps.research.urls")),
    path("", include("apps.web3.urls")),
    path("health/", health_check, name="health_check"),
    # Progressive Web App. The worker must be served from the root to control "/".
    path("manifest.webmanifest", pwa.manifest, name="pwa_manifest"),
    path("sw.js", pwa.service_worker, name="pwa_service_worker"),
    path("offline/", pwa.offline, name="pwa_offline"),
    path("favicon.ico", pwa.favicon, name="favicon"),
    path("api/v1/", include("apps.api.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
