from django.urls import path

from . import views

app_name = "connectors"
urlpatterns = [
    path("assistant/connections/sandbox/authorize/", views.sandbox_authorize, name="sandbox_authorize"),
    path("assistant/connections/<uuid:connection_id>/", views.detail, name="detail"),
    path("assistant/connections/<uuid:connection_id>/disconnect/", views.disconnect_view, name="disconnect"),
    path("assistant/connections/<slug:slug>/connect/", views.connect, name="connect"),
    path("assistant/connections/<slug:slug>/callback/", views.callback, name="callback"),
]
