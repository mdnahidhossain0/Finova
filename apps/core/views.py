"""Health check and shared views."""

import logging
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.decorators import user_passes_test
from django.core.exceptions import ImproperlyConfigured, PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import connection
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone

from apps.agentguard.models import ConditionalPayment
from apps.agentguard.services import resolve_dispute
from apps.ai_gateway.models import AIProviderConfig
from apps.ai_gateway.services import save_provider
from apps.audit.models import AuditEvent, OperationalRun
from apps.money_requests.models import MoneyRequest
from apps.wallet.services import ensure_wallets, legacy_wallets
from security.authorization import has_explicit_permission

from .forms import ProviderForm, ResolutionForm

logger = logging.getLogger(__name__)


def home(request):
    if request.user.is_authenticated:
        return redirect("assistant:index")
    return render(request, "home.html")


@login_required
def dashboard(request):
    wallets = ensure_wallets(request.user)
    requests = MoneyRequest.objects.filter(
        Q(requester=request.user) | Q(payer=request.user)
    ).select_related("requester", "payer").order_by("-created_at")
    wallet = wallets[0]
    context = {
        "wallet": wallet,
        "available_minor": wallet.balance_minor - wallet.reserved_minor,
        "legacy_wallets": legacy_wallets(request.user),
        "incoming": requests.filter(payer=request.user)[:5],
        "outgoing": requests.filter(requester=request.user)[:5],
    }
    return render(request, "dashboard.html", context)


@login_required
def activity(request):
    events = AuditEvent.objects.filter(actor=request.user).order_by("-created_at")
    return render(request, "activity.html", {"page": Paginator(events, 30).get_page(request.GET.get("page"))})


def _staff(user):
    return user.is_active and user.is_staff


@user_passes_test(_staff)
def operations(request):
    can_resolve = has_explicit_permission(request.user, "agentguard.resolve_dispute")
    can_audit = has_explicit_permission(request.user, "audit.view_auditevent")
    can_recover = has_explicit_permission(request.user, "audit.view_recovery_status")
    return render(request, "operations/index.html", {
        "can_resolve": can_resolve,
        "can_audit": can_audit,
        "can_recover": can_recover,
        "dispute_count": ConditionalPayment.objects.filter(status=ConditionalPayment.Status.DISPUTED).count() if can_resolve else None,
    })


@login_required
def disputes(request):
    if not has_explicit_permission(request.user, "agentguard.resolve_dispute"):
        raise PermissionDenied("Explicit dispute permission is required.")
    items = ConditionalPayment.objects.filter(status=ConditionalPayment.Status.DISPUTED).select_related("task", "task__owner", "task__worker").order_by("dispute_opened_at")
    return render(request, "operations/disputes.html", {"items": items, "form": ResolutionForm()})


@login_required
def resolve(request, payment_id):
    if request.method != "POST" or not has_explicit_permission(request.user, "agentguard.resolve_dispute"):
        raise PermissionDenied("Explicit dispute permission is required.")
    payment = ConditionalPayment.objects.get(pk=payment_id)
    if payment.dispute_opened_at and payment.dispute_opened_at > timezone.now() - timedelta(hours=24):
        messages.error(request, "The 24-hour party negotiation window is still open.")
    else:
        form = ResolutionForm(request.POST)
        if form.is_valid():
            resolve_dispute(payment=payment, operator=request.user, outcome=form.cleaned_data["outcome"], reason=form.cleaned_data["reason"])
            messages.success(request, "Dispute resolved with a full settlement.")
    return redirect("operations:disputes")


@login_required
def security_events(request):
    if not has_explicit_permission(request.user, "audit.view_auditevent"):
        raise PermissionDenied("Explicit audit permission is required.")
    events = AuditEvent.objects.exclude(outcome="SUCCESS").order_by("-created_at")
    return render(request, "operations/security.html", {"page": Paginator(events, 50).get_page(request.GET.get("page"))})


@login_required
def providers(request):
    if not request.user.is_superuser:
        raise PermissionDenied("Only the superadmin can configure providers.")
    form = ProviderForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            save_provider(actor=request.user, **form.cleaned_data)
        except (ImproperlyConfigured, ValidationError) as exc:
            form.add_error(None, str(exc))
        else:
            messages.success(request, "Encrypted provider configuration saved.")
            return redirect("operations:providers")
    return render(request, "operations/providers.html", {"form": form, "providers": AIProviderConfig.objects.order_by("name")})


@login_required
def recovery(request):
    if not has_explicit_permission(request.user, "audit.view_recovery_status"):
        raise PermissionDenied("Explicit recovery permission is required.")
    return render(request, "operations/recovery.html", {"runs": OperationalRun.objects.filter(kind__in=("RETENTION", "BACKUP", "RESTORE")).order_by("-created_at")[:20]})


def health_check(request):
    """Return service and database health status.

    Used by Docker health checks and monitoring.
    """
    db_ok = False
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        db_ok = True
    except Exception:
        logger.exception("Health check database probe failed")

    status = "healthy" if db_ok else "degraded"
    http_status = 200 if db_ok else 503

    return JsonResponse(
        {
            "status": status,
            "database": "connected" if db_ok else "unavailable",
        },
        status=http_status,
    )
