from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render

from .models import BudgetEstimate, ProjectPlan


@login_required
def index(request):
    items = BudgetEstimate.objects.filter(owner=request.user)
    return render(request, "budgets/index.html", {"page": Paginator(items, 20).get_page(request.GET.get("page"))})


@login_required
def detail(request, estimate_id):
    return render(request, "budgets/detail.html", {"estimate": get_object_or_404(BudgetEstimate, pk=estimate_id, owner=request.user)})


@login_required
def plans(request):
    items = ProjectPlan.objects.filter(owner=request.user)
    return render(request, "budgets/plans.html", {"page": Paginator(items, 20).get_page(request.GET.get("page"))})


@login_required
def plan_detail(request, plan_id):
    return render(request, "budgets/plan_detail.html", {"plan": get_object_or_404(ProjectPlan, pk=plan_id, owner=request.user)})

