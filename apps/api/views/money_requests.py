from django.db.models import Q
from django.http import Http404

from apps.money_requests.forms import MoneyRequestForm
from apps.money_requests.models import MoneyRequest
from apps.money_requests.services import cancel_request, create_request, respond

from ..drafts import require_password
from ..http import ApiError, api_view, form_data, json_response, paginate, parse_json, raise_form_errors
from ..serializers import serialize_money_request


def _visible(user):
    return MoneyRequest.objects.filter(Q(requester=user) | Q(payer=user)).select_related(
        "requester__profile", "payer__profile",
    )


def _get(user, request_id):
    item = _visible(user).filter(pk=request_id).first()
    if item is None:
        raise Http404
    return item


@api_view(["GET", "POST"])
def collection(request):
    if request.method == "POST":
        form = MoneyRequestForm(form_data(parse_json(request), ("payer_key", "amount", "currency", "note")))
        if not form.is_valid():
            raise_form_errors(form)
        item = create_request(
            requester=request.user,
            payer=form.payer,
            amount_minor=form.amount_minor,
            currency=form.cleaned_data["currency"],
            note=form.cleaned_data["note"],
        )
        return json_response({"money_request": serialize_money_request(_get(request.user, item.pk), request.user)}, status=201)
    items = _visible(request.user)
    role = request.GET.get("role", "all")
    if role == "incoming":
        items = items.filter(payer=request.user)
    elif role == "outgoing":
        items = items.filter(requester=request.user)
    elif role != "all":
        raise ApiError(400, "invalid_filter", "role must be incoming, outgoing or all.")
    status = request.GET.get("status")
    if status:
        if status not in MoneyRequest.Status.values:
            raise ApiError(400, "invalid_filter", "Unknown status.")
        items = items.filter(status=status)
    return json_response(paginate(request, items.order_by("-created_at"), lambda item: serialize_money_request(item, request.user)))


@api_view(["GET"])
def detail(request, request_id):
    return json_response({"money_request": serialize_money_request(_get(request.user, request_id), request.user)})


@api_view(["POST"])
def accept(request, request_id):
    """Paying a request moves money, so it needs the password like a transfer does."""
    _get(request.user, request_id)
    require_password(request.user, parse_json(request).get("password"))
    respond(request_id=request_id, actor=request.user, accept=True, step_up_verified=True)
    return json_response({"money_request": serialize_money_request(_get(request.user, request_id), request.user)})


@api_view(["POST"])
def decline(request, request_id):
    _get(request.user, request_id)
    respond(request_id=request_id, actor=request.user, accept=False)
    return json_response({"money_request": serialize_money_request(_get(request.user, request_id), request.user)})


@api_view(["POST"])
def cancel(request, request_id):
    _get(request.user, request_id)
    cancel_request(request_id=request_id, actor=request.user)
    return json_response({"money_request": serialize_money_request(_get(request.user, request_id), request.user)})
