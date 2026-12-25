from django.urls import path

from . import views

app_name = "money_requests"
urlpatterns = [
    path("receive/", views.receive, name="receive"),
    path("receive/deposit/", views.deposit, name="deposit"),
    path("money-requests/", views.index, name="index"),
    path("money-requests/new/", views.create, name="create"),
    path("money-requests/<uuid:request_id>/", views.detail, name="detail"),
    path("money-requests/<uuid:request_id>/cancel/", views.cancel, name="cancel"),
    path("money-requests/<uuid:request_id>/<str:decision>/", views.respond_view, name="respond"),
]
