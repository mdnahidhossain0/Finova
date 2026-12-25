"""AgentGuard tasks: create, submit, verify, fund, release and dispute.

Funding reserves the owner's USDT and release pays the worker, so the API requires the
account password for both (the mobile app adds device biometrics on top).
"""

from django.db.models import Q
from django.http import Http404

from apps.agentguard.forms import DisputeForm, FundingForm, TaskForm, VerificationForm
from apps.agentguard.models import AgentTask, ConditionalPayment
from apps.agentguard.services import create_task, dispute_task, fund_task, record_verification, release_task, submit_artifact
from apps.audit.models import AuditEvent

from ..drafts import require_password
from ..http import ApiError, api_view, form_data, iso, json_response, money, paginate, parse_json, raise_form_errors
from ..serializers import party, serialize_event

ARTIFACT_TEXT_LIMIT = 20_000


def _tasks(user):
    return AgentTask.objects.filter(Q(owner=user) | Q(worker=user)).select_related("owner__profile", "worker__profile")


def _task(user, task_id):
    item = _tasks(user).filter(pk=task_id).first()
    if item is None:
        raise Http404
    return item


def serialize_task(task, viewer):
    return {
        "id": str(task.pk),
        "title": task.title,
        "status": task.status,
        "role": "OWNER" if task.owner_id == viewer.pk else "WORKER",
        "owner": party(task.owner),
        "worker": party(task.worker),
        "deadline": iso(task.deadline),
        "created_at": iso(task.created_at),
    }


def _detail(task, viewer):
    policy = task.policies.filter(is_active=True).order_by("-version").first()
    payment = ConditionalPayment.objects.filter(task=task).first()
    verification = task.verification_runs.order_by("-created_at").first()
    is_owner = task.owner_id == viewer.pk
    is_worker = task.worker_id == viewer.pk
    funded = payment is not None and payment.status == ConditionalPayment.Status.FUNDED
    activity = AuditEvent.objects.filter(object_id__in=[str(task.pk), *[str(pk) for pk in task.intents.values_list("pk", flat=True)]]).order_by("-created_at")[:20]
    return {
        "task": serialize_task(task, viewer),
        "policy": None if policy is None else {
            "version": policy.version,
            "budget": money(policy.max_spend_minor, policy.currency),
            "allowed_tools": policy.allowed_tools,
            "allowed_actions": policy.allowed_actions,
        },
        "criteria": [{"description": item.description, "required": item.required} for item in task.criteria.order_by("pk")],
        "artifacts": [
            {"id": str(item.pk), "text": item.text[:2000], "file_name": item.original_name, "sha256": item.sha256, "created_at": iso(item.created_at)}
            for item in task.artifacts.order_by("-created_at")[:10]
        ],
        "verification": None if verification is None else {"verdict": verification.verdict, "notes": (verification.evidence or {}).get("notes", ""), "created_at": iso(verification.created_at)},
        "payment": None if payment is None else {
            "amount": money(payment.amount_minor, payment.currency),
            "status": payment.status,
            "dispute_reason": payment.dispute_reason,
            "created_at": iso(payment.created_at),
        },
        "can": {
            "submit": is_worker and task.status in (AgentTask.Status.READY, AgentTask.Status.RUNNING, AgentTask.Status.SUBMITTED, AgentTask.Status.FAILED),
            "verify": is_owner and task.artifacts.exists() and task.status == AgentTask.Status.SUBMITTED,
            "fund": is_owner and payment is None,
            "release": is_owner and funded and verification is not None and verification.verdict == "PASS",
            "dispute": (is_owner or is_worker) and funded,
        },
        "activity": [serialize_event(item) for item in activity],
    }


@api_view(["GET", "POST"])
def tasks(request):
    if request.method == "POST":
        form = TaskForm(form_data(parse_json(request), ("worker_key", "title", "deadline", "budget", "currency", "allowed_tools", "allowed_actions", "acceptance_criteria")))
        if not form.is_valid():
            raise_form_errors(form)
        if form.worker == request.user:
            raise ApiError(400, "validation_error", "Check the highlighted fields.", {"worker_key": ["Task owner and worker must differ."]})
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
        return json_response(_detail(_task(request.user, task.pk), request.user), status=201)
    items = _tasks(request.user)
    role = request.GET.get("role", "all")
    if role == "owner":
        items = items.filter(owner=request.user)
    elif role == "worker":
        items = items.filter(worker=request.user)
    elif role != "all":
        raise ApiError(400, "invalid_filter", "role must be owner, worker or all.")
    return json_response(paginate(request, items.order_by("-created_at"), lambda item: serialize_task(item, request.user)))


@api_view(["GET"])
def task(request, task_id):
    return json_response(_detail(_task(request.user, task_id), request.user))


@api_view(["POST"])
def submit(request, task_id):
    """Text deliverables only on mobile; file uploads stay on the web form, which validates them."""
    item = _task(request.user, task_id)
    text = parse_json(request).get("text", "")
    if not isinstance(text, str) or not text.strip() or len(text) > ARTIFACT_TEXT_LIMIT:
        raise ApiError(400, "validation_error", "Check the highlighted fields.", {"text": [f"Enter between 1 and {ARTIFACT_TEXT_LIMIT} characters."]})
    submit_artifact(task=item, actor=request.user, text=text)
    return json_response(_detail(_task(request.user, task_id), request.user), status=201)


@api_view(["POST"])
def verify(request, task_id):
    item = _task(request.user, task_id)
    form = VerificationForm(form_data(parse_json(request), ("verdict", "notes")))
    if not form.is_valid():
        raise_form_errors(form)
    record_verification(task=item, actor=request.user, verdict=form.cleaned_data["verdict"], notes=form.cleaned_data["notes"])
    return json_response(_detail(_task(request.user, task_id), request.user))


@api_view(["POST"])
def fund(request, task_id):
    item = _task(request.user, task_id)
    data = parse_json(request)
    form = FundingForm(form_data(data, ("amount",)))
    if not form.is_valid():
        raise_form_errors(form)
    require_password(request.user, data.get("password"))
    fund_task(task=item, actor=request.user, amount_minor=int(form.cleaned_data["amount"] * 100))
    return json_response(_detail(_task(request.user, task_id), request.user))


@api_view(["POST"])
def release(request, task_id):
    item = _task(request.user, task_id)
    require_password(request.user, parse_json(request).get("password"))
    release_task(task=item, actor=request.user)
    return json_response(_detail(_task(request.user, task_id), request.user))


@api_view(["POST"])
def dispute(request, task_id):
    item = _task(request.user, task_id)
    form = DisputeForm(form_data(parse_json(request), ("reason",)))
    if not form.is_valid():
        raise_form_errors(form)
    dispute_task(task=item, actor=request.user, reason=form.cleaned_data["reason"])
    return json_response(_detail(_task(request.user, task_id), request.user))
