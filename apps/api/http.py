"""JSON plumbing for the mobile API: parsing, errors, auth decorator, pagination."""

import functools
import json
import logging

from django.core.exceptions import PermissionDenied, RequestDataTooBig, ValidationError
from django.core.paginator import EmptyPage, Paginator
from django.http import Http404, JsonResponse
from django.views.decorators.csrf import csrf_exempt

logger = logging.getLogger(__name__)

MAX_PAGE_SIZE = 50


class ApiError(Exception):
    def __init__(self, status, code, message, fields=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.fields = fields or {}


def json_response(data, status=200):
    response = JsonResponse(data, status=status, safe=isinstance(data, dict))
    response["Cache-Control"] = "no-store"
    return response


def error_response(status, code, message, fields=None, retry_after=None):
    body = {"error": {"code": code, "message": message}}
    if fields:
        body["error"]["fields"] = fields
    response = json_response(body, status=status)
    if retry_after:
        response["Retry-After"] = str(retry_after)
    return response


def parse_json(request):
    if not request.body:
        return {}
    if "application/json" not in request.headers.get("Content-Type", ""):
        raise ApiError(415, "unsupported_media_type", "Send a JSON body with Content-Type application/json.")
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ApiError(400, "invalid_json", "The request body is not valid JSON.") from exc
    if not isinstance(data, dict):
        raise ApiError(400, "invalid_json", "The request body must be a JSON object.")
    return data


def form_data(data, fields):
    """Pick known keys and coerce scalars to strings, the way an HTML form would post them."""
    picked = {}
    for name in fields:
        if name not in data or data[name] is None:
            continue
        value = data[name]
        if isinstance(value, bool):
            picked[name] = "on" if value else ""
        elif isinstance(value, (str, int, float)):
            picked[name] = str(value)
        else:
            raise ApiError(400, "invalid_field", f"{name} must be a string, number or boolean.", {name: ["Invalid value."]})
    return picked


def form_errors(form):
    errors = {field: [str(message) for message in messages] for field, messages in form.errors.items()}
    non_field = errors.pop("__all__", [])
    message = non_field[0] if non_field else "Check the highlighted fields."
    return ApiError(400, "validation_error", message, errors)


def raise_form_errors(form):
    raise form_errors(form)


def exception_messages(exc):
    if hasattr(exc, "messages"):
        return "; ".join(str(message) for message in exc.messages)
    return str(exc) or "This action is not allowed."


def api_view(methods, *, auth=True):
    """Wrap a view: method check, bearer auth, JSON errors, no CSRF (no cookies are honored)."""
    allowed = tuple(method.upper() for method in methods)

    def decorator(view):
        @csrf_exempt
        @functools.wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.method not in allowed:
                response = error_response(405, "method_not_allowed", "Method not allowed.")
                response["Allow"] = ", ".join(allowed)
                return response
            if auth and not request.user.is_authenticated:
                return error_response(401, "not_authenticated", "Sign in again to continue.")
            try:
                return view(request, *args, **kwargs)
            except ApiError as exc:
                return error_response(exc.status, exc.code, exc.message, exc.fields)
            except RequestDataTooBig:
                return error_response(413, "too_large", "The request is too large.")
            except Http404:
                return error_response(404, "not_found", "Not found.")
            except PermissionDenied as exc:
                return error_response(403, "forbidden", exception_messages(exc))
            except ValidationError as exc:
                return error_response(400, "validation_error", exception_messages(exc))

        return wrapper

    return decorator


def paginate(request, queryset, serializer, *, default_size=20):
    try:
        size = max(1, min(int(request.GET.get("page_size", default_size)), MAX_PAGE_SIZE))
        number = max(1, int(request.GET.get("page", 1)))
    except (TypeError, ValueError) as exc:
        raise ApiError(400, "invalid_page", "page and page_size must be positive integers.") from exc
    paginator = Paginator(queryset, size)
    try:
        page = paginator.page(number)
    except EmptyPage:
        return {"results": [], "page": number, "page_size": size, "total_pages": paginator.num_pages, "total": paginator.count, "has_next": False}
    return {
        "results": [serializer(item) for item in page],
        "page": number,
        "page_size": size,
        "total_pages": paginator.num_pages,
        "total": paginator.count,
        "has_next": page.has_next(),
    }


def money(amount_minor, currency):
    """Amounts travel as integer minor units plus a display string; never floats."""
    sign = "-" if amount_minor < 0 else ""
    value = abs(amount_minor)
    return {"minor": amount_minor, "currency": currency, "display": f"{sign}{value // 100:,}.{value % 100:02d}"}


def iso(value):
    return value.isoformat() if value else None
