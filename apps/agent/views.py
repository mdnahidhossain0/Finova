from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from apps.connectors.models import Connection
from apps.connectors.providers import ProviderError
from apps.connectors.services import active_connections, use_connection

from .agents import AGENT_LABELS
from .forms import PreferenceForm, TaskForm
from .models import ApprovalRequest, CommerceTask, Notification, ShoppingMemory
from .services import approve, cancel_task, create_task, get_preferences, mark_notifications_read, reject, start_run

EXAMPLES = (
    "Find the best laptop under ৳80,000, compare connected stores and add the best option to my cart.",
    "Book the cheapest flight from Dhaka to Cox's Bazar.",
    "Find a hotel in Cox's Bazar under $50 and hold the best one.",
    "Order kacchi biryani for dinner under ৳1,500.",
)


def _error_text(exc):
    return "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)


@login_required
def index(request):
    form = TaskForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            task = create_task(owner=request.user, text=form.cleaned_data["text"])
        except (ValidationError, PermissionDenied) as exc:
            form.add_error("text", _error_text(exc))
        else:
            return redirect("agent:detail", task_id=task.pk)
    tasks = CommerceTask.objects.filter(owner=request.user)[:30]
    notifications = Notification.objects.filter(owner=request.user).select_related("task")[:15]
    return render(request, "agent/index.html", {
        "form": form, "tasks": tasks, "notifications": notifications, "examples": EXAMPLES,
        "connection_count": len(active_connections(request.user)),
        "unread": Notification.objects.filter(owner=request.user, read_at__isnull=True).count(),
    })


def _serialize(task):
    steps = list(task.steps.order_by("position"))
    logs = list(task.logs.order_by("-created_at", "-pk")[:200])
    logs.reverse()
    return {
        "status": task.status, "status_label": task.get_status_display(), "active": task.is_active,
        "steps": [{"position": s.position, "agent": AGENT_LABELS.get(s.agent, s.agent), "title": s.title,
                   "status": s.status, "status_label": s.get_status_display(), "requires_approval": s.requires_approval} for s in steps],
        "logs": [{"id": entry.pk, "level": entry.level, "agent": AGENT_LABELS.get(entry.agent, entry.agent), "message": entry.message,
                  "at": entry.created_at.isoformat()} for entry in logs],
        "pending_approvals": task.approvals.filter(status=ApprovalRequest.Status.PENDING).count(),
    }


@login_required
def detail(request, task_id):
    task = get_object_or_404(CommerceTask, pk=task_id, owner=request.user)
    mark_notifications_read(request.user, task)
    state = _serialize(task)
    compare = task.steps.filter(agent="compare").order_by("-position").first()
    return render(request, "agent/detail.html", {
        "task": task, "state": state, "steps": task.steps.select_related("connection").order_by("position"),
        "logs": task.logs.order_by("created_at", "pk")[:200],
        "ranked": (compare.output.get("ranked", []) if compare else [])[:6],
        "approvals": task.approvals.select_related("connection").all(),
        "intent": task.plan.get("intent", {}), "budget_usd_minor": task.plan.get("budget_usd_minor"),
    })


@login_required
@require_GET
def progress(request, task_id):
    task = get_object_or_404(CommerceTask, pk=task_id, owner=request.user)
    response = JsonResponse(_serialize(task))
    response["Cache-Control"] = "no-store"
    return response


@login_required
@require_POST
def run_view(request, task_id):
    task = get_object_or_404(CommerceTask, pk=task_id, owner=request.user)
    try:
        start_run(task=task, actor=request.user)
    except (ValidationError, PermissionDenied) as exc:
        messages.error(request, _error_text(exc))
    return redirect("agent:detail", task_id=task.pk)


@login_required
@require_POST
def cancel_view(request, task_id):
    task = get_object_or_404(CommerceTask, pk=task_id, owner=request.user)
    cancel_task(task=task, actor=request.user)
    messages.success(request, "Task cancelled.")
    return redirect("agent:detail", task_id=task.pk)


@login_required
@require_POST
def approve_view(request, task_id, approval_id):
    approval = get_object_or_404(ApprovalRequest, pk=approval_id, task_id=task_id, owner=request.user)
    try:
        approve(approval_id=approval.pk, actor=request.user, fingerprint=request.POST.get("fingerprint", ""))
    except (ValidationError, PermissionDenied) as exc:
        messages.error(request, _error_text(exc))
    else:
        messages.success(request, "Approved. The assistant carried out exactly what you reviewed.")
    return redirect("agent:detail", task_id=task_id)


@login_required
@require_POST
def reject_view(request, task_id, approval_id):
    approval = get_object_or_404(ApprovalRequest, pk=approval_id, task_id=task_id, owner=request.user)
    try:
        reject(approval_id=approval.pk, actor=request.user)
    except (ValidationError, PermissionDenied) as exc:
        messages.error(request, _error_text(exc))
    else:
        messages.success(request, "Declined. Nothing was changed.")
    return redirect("agent:detail", task_id=task_id)


@login_required
@require_POST
def notifications_read(request):
    mark_notifications_read(request.user)
    return redirect("agent:index")


@login_required
def preferences(request):
    preference = get_preferences(request.user)
    initial = {
        "priority": preference.priority, "favorite_brands": ", ".join(preference.favorite_brands),
        "avoided_brands": ", ".join(preference.avoided_brands), "preferred_providers": preference.preferred_providers,
        "spend_cap": f"{preference.spend_cap_usd_minor / 100:.2f}" if preference.spend_cap_usd_minor else "",
        "auto_search": preference.auto_search, "remember_history": preference.remember_history,
    }
    form = PreferenceForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        preference.priority = data["priority"]
        preference.favorite_brands = data["favorite_brands"]
        preference.avoided_brands = data["avoided_brands"]
        preference.preferred_providers = data["preferred_providers"]
        preference.spend_cap_usd_minor = data["spend_cap"]
        preference.auto_search = data["auto_search"]
        preference.remember_history = data["remember_history"]
        preference.save()
        if not preference.remember_history:
            ShoppingMemory.objects.filter(owner=request.user).delete()
        messages.success(request, "Preferences saved.")
        return redirect("agent:preferences")
    return render(request, "agent/preferences.html", {
        "form": form, "memories": ShoppingMemory.objects.filter(owner=request.user)[:50],
    })


@login_required
@require_POST
def forget(request):
    memory_id = request.POST.get("memory_id")
    memories = ShoppingMemory.objects.filter(owner=request.user)
    if memory_id:
        memories = memories.filter(pk=memory_id if str(memory_id).isdigit() else -1)
    deleted, _ = memories.delete()
    messages.success(request, "Shopping history cleared." if not memory_id else "Removed from your shopping history.")
    return redirect("agent:preferences")


def _cart_capability(connection):
    for code in ("cart.write", "order.place", "catalog.search", "food.search"):
        if connection.allows(code):
            return code
    return None


@login_required
def cart(request):
    carts = []
    for connection in active_connections(request.user):
        if "cart.write" not in connection.spec.capabilities:
            continue
        capability = _cart_capability(connection)
        entry = {"connection": connection, "lines": [], "error": "", "can_edit": connection.allows("cart.write")}
        if capability is None:
            entry["error"] = "Grant a permission for this store to see its cart here."
        else:
            try:
                with use_connection(connection, capability) as (adapter, token):
                    entry["lines"] = adapter.get_cart(token, scope=capability)
            except (ProviderError, PermissionDenied, ValidationError) as exc:
                entry["error"] = _error_text(exc)
        entry["total"] = sum(line["total_usd_minor"] for line in entry["lines"])
        carts.append(entry)
    return render(request, "agent/cart.html", {"carts": carts})


@login_required
@require_POST
def cart_remove(request, connection_id):
    connection = get_object_or_404(Connection, pk=connection_id, owner=request.user, status=Connection.Status.ACTIVE)
    try:
        with use_connection(connection, "cart.write") as (adapter, token):
            adapter.remove_from_cart(token, sku=request.POST.get("sku", "")[:60])
    except (ProviderError, PermissionDenied, ValidationError) as exc:
        messages.error(request, _error_text(exc))
    else:
        messages.success(request, "Removed from cart.")
    return redirect("agent:cart")
