"""Saved budget estimates and project plans (read-only, as on the web)."""

import json

from django.http import Http404

from apps.budgets.models import BudgetEstimate, ProjectPlan

from ..http import api_view, iso, json_response, money, paginate


def _text_list(values):
    return [value if isinstance(value, str) else json.dumps(value, sort_keys=True) for value in (values or [])]


def _amount(minor, currency):
    return None if minor is None else money(minor, currency)


def serialize_estimate(item, *, full=False):
    data = {
        "id": str(item.pk),
        "title": item.title,
        "version": item.version,
        "currency": item.currency,
        "confidence": item.confidence,
        "low": _amount(item.low_estimate_minor, item.currency),
        "typical": _amount(item.typical_estimate_minor, item.currency),
        "high": _amount(item.high_estimate_minor, item.currency),
        "created_at": iso(item.created_at),
    }
    if full:
        data.update({
            "scope_summary": item.scope_summary,
            "line_items": _text_list(item.line_items),
            "assumptions": _text_list(item.assumptions),
            "exclusions": _text_list(item.exclusions),
            "sources": [{"title": source.title, "url": source.url} for source in item.sources.all()[:30]],
        })
    return data


def serialize_plan(item, *, full=False):
    data = {"id": str(item.pk), "title": item.title, "created_at": iso(item.created_at)}
    if full:
        data.update({
            "summary": item.summary,
            "requirements": _text_list(item.requirements),
            "deliverables": _text_list(item.deliverables),
            "dependencies": _text_list(item.dependencies),
            "risks": _text_list(item.risks),
            "next_actions": _text_list(item.next_actions),
        })
    return data


@api_view(["GET"])
def budgets(request):
    return json_response(paginate(request, BudgetEstimate.objects.filter(owner=request.user).order_by("-created_at"), serialize_estimate))


@api_view(["GET"])
def budget(request, estimate_id):
    item = BudgetEstimate.objects.filter(pk=estimate_id, owner=request.user).first()
    if item is None:
        raise Http404
    return json_response({"budget": serialize_estimate(item, full=True)})


@api_view(["GET"])
def plans(request):
    return json_response(paginate(request, ProjectPlan.objects.filter(owner=request.user).order_by("-created_at"), serialize_plan))


@api_view(["GET"])
def plan(request, plan_id):
    item = ProjectPlan.objects.filter(pk=plan_id, owner=request.user).first()
    if item is None:
        raise Http404
    return json_response({"plan": serialize_plan(item, full=True)})
