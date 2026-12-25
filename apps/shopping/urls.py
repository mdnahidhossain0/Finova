from django.urls import path

from . import views

app_name = "shopping"
urlpatterns = [
    path("shopping/search/", views.search, name="search"),
    path("shopping/items/<int:item_id>/proposal/", views.proposal_create, name="proposal_create"),
    path("proposals/<uuid:proposal_id>/", views.proposal_detail, name="proposal_detail"),
    path("proposals/<uuid:proposal_id>/approve/", views.proposal_approve, name="proposal_approve"),
]
