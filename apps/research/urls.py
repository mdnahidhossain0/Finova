from django.urls import path

from . import views

app_name = "research"
urlpatterns = [path("research/sources/<uuid:source_id>/fetch/", views.fetch, name="fetch")]
