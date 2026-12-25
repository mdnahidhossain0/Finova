from django.urls import path

from . import views

app_name = "budgets"
urlpatterns = [
    path("budgets/", views.index, name="index"),
    path("budgets/<uuid:estimate_id>/", views.detail, name="detail"),
    path("plans/", views.plans, name="plans"),
    path("plans/<uuid:plan_id>/", views.plan_detail, name="plan_detail"),
]

