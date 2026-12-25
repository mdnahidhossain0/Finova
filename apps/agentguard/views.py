from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from apps.audit.models import AuditEvent

from .forms import ArtifactForm, DisputeForm, FundingForm, StepUpPasswordForm, TaskForm, VerificationForm
from .models import AgentTask
from .services import create_task, dispute_task, fund_task, record_verification, release_task, submit_artifact


def _password_confirmed(request):
    form = StepUpPasswordForm(request.POST)
    return form.is_valid() and request.user.check_password(form.cleaned_data["password"])


def _task_for(user, task_id):
    return get_object_or_404(AgentTask.objects.select_related("owner", "worker"), Q(owner=user) | Q(worker=user), pk=task_id)


@login_required
def index(request):
    tasks = AgentTask.objects.filter(Q(owner=request.user) | Q(worker=request.user)).select_related("owner", "worker").order_by("-created_at")
    return render(request, "agentguard/index.html", {"tasks": tasks})


@login_required
@transaction.atomic
def create(request):
    form = TaskForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if form.worker == request.user:
            form.add_error("worker_key", "Task owner and worker must differ.")
        else:
            try:
                task = create_task(
                    owner=request.user,
                    worker=form.worker,
                    title=form.cleaned_data["title"],
                    deadline=form.cleaned_data["deadline"],
                    budget_minor=int(form.cleaned_data["budget"] * 100),
                    currency=form.cleaned_data["currency"],
                    allowed_tools=form.cleaned_data["allowed_tools"],
                    allowed_actions=form.cleaned_data["allowed_actions"],
                    criteria=form.criteria,
                )
            except ValidationError as exc:
                form.add_error(None, "; ".join(exc.messages))
                return render(request, "agentguard/form.html", {"form": form})
            return redirect("agentguard:detail", task_id=task.pk)
    return render(request, "agentguard/form.html", {"form": form})


@login_required
def detail(request, task_id):
    task = _task_for(request.user, task_id)
    policy = task.policies.filter(is_active=True).order_by("-version").first()
    activity = AuditEvent.objects.filter(object_id__in=[str(task.pk), *[str(i.pk) for i in task.intents.all()]]).order_by("-created_at")[:20]
    return render(request, "agentguard/detail.html", {
        "task": task, "policy": policy, "artifact_form": ArtifactForm(), "verification_form": VerificationForm(),
        "funding_form": FundingForm(), "step_up_form": StepUpPasswordForm(), "dispute_form": DisputeForm(), "activity": activity,
    })


@login_required
def submit(request, task_id):
    task = _task_for(request.user, task_id)
    if request.user != task.worker or request.method != "POST":
        raise PermissionDenied("Only the assigned worker can submit an artifact.")
    form = ArtifactForm(request.POST, request.FILES)
    if form.is_valid():
        submit_artifact(task=task, actor=request.user, text=form.cleaned_data["text"], upload=form.cleaned_data.get("file"))
        messages.success(request, "Artifact submitted for independent verification.")
    else:
        messages.error(request, "Artifact was not accepted: " + " ".join(form.non_field_errors()))
    return redirect("agentguard:detail", task_id=task.pk)


@login_required
def verify(request, task_id):
    task = _task_for(request.user, task_id)
    if request.user != task.owner or request.method != "POST":
        raise PermissionDenied("Only the task owner can record verification.")
    form = VerificationForm(request.POST)
    if form.is_valid() and task.artifacts.exists():
        record_verification(task=task, actor=request.user, verdict=form.cleaned_data["verdict"], notes=form.cleaned_data["notes"])
        messages.success(request, "Verification result recorded.")
    else:
        messages.error(request, "A submitted artifact and complete verification result are required.")
    return redirect("agentguard:detail", task_id=task.pk)


@login_required
def fund(request, task_id):
    task = _task_for(request.user, task_id)
    if request.user != task.owner or request.method != "POST":
        raise PermissionDenied("Only the task owner can fund the hold.")
    form = FundingForm(request.POST)
    if not _password_confirmed(request):
        messages.error(request, "Password is incorrect. Funds were not reserved.")
    elif form.is_valid():
        try:
            fund_task(task=task, actor=request.user, amount_minor=int(form.cleaned_data["amount"] * 100))
            messages.success(request, "Funds reserved for this task.")
        except (PermissionDenied, ValidationError) as exc:
            messages.error(request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc))
    return redirect("agentguard:detail", task_id=task.pk)


@login_required
def release(request, task_id):
    task = _task_for(request.user, task_id)
    if request.user != task.owner or request.method != "POST":
        raise PermissionDenied("Only the owner can approve release.")
    if not _password_confirmed(request):
        messages.error(request, "Password is incorrect. The payment was not released.")
        return redirect("agentguard:detail", task_id=task.pk)
    try:
        release_task(task=task, actor=request.user)
        messages.success(request, "Verified payment released.")
    except (PermissionDenied, ValidationError) as exc:
        messages.error(request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc))
    return redirect("agentguard:detail", task_id=task.pk)


@login_required
def dispute(request, task_id):
    task = _task_for(request.user, task_id)
    if request.method != "POST":
        raise PermissionDenied("Use the dispute action.")
    form = DisputeForm(request.POST)
    if form.is_valid():
        try:
            dispute_task(task=task, actor=request.user, reason=form.cleaned_data["reason"])
            messages.success(request, "Dispute opened; settlement is frozen.")
        except (PermissionDenied, ValidationError) as exc:
            messages.error(request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc))
    return redirect("agentguard:detail", task_id=task.pk)
