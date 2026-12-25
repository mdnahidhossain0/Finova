from django.urls import path

from . import views

app_name = "agentguard"
urlpatterns = [
    path("tasks/", views.index, name="index"),
    path("tasks/new/", views.create, name="create"),
    path("tasks/<uuid:task_id>/", views.detail, name="detail"),
    path("tasks/<uuid:task_id>/submit/", views.submit, name="submit"),
    path("tasks/<uuid:task_id>/verify/", views.verify, name="verify"),
    path("tasks/<uuid:task_id>/fund/", views.fund, name="fund"),
    path("payments/<uuid:task_id>/release/", views.release, name="release"),
    path("payments/<uuid:task_id>/dispute/", views.dispute, name="dispute"),
]
