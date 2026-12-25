from django.urls import path

from . import views

app_name = "operations"
urlpatterns = [
    path("", views.operations, name="index"),
    path("disputes/", views.disputes, name="disputes"),
    path("disputes/<uuid:payment_id>/resolve/", views.resolve, name="resolve"),
    path("security/", views.security_events, name="security"),
    path("providers/", views.providers, name="providers"),
    path("recovery/", views.recovery, name="recovery"),
]
