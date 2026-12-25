from django.urls import path

from . import views

app_name = "assistant"
urlpatterns = [
    path("assistant/", views.index, name="index"),
    path("assistant/apps/", views.apps, name="apps"),
    path("assistant/apps/<slug:slug>/", views.app_detail, name="app_detail"),
    path("assistant/new/", views.new, name="new"),
    path("assistant/<uuid:conversation_id>/", views.detail, name="detail"),
    path("assistant/<uuid:conversation_id>/delete/", views.delete_conversation, name="delete_conversation"),
    path("assistant/<uuid:conversation_id>/rename/", views.rename_conversation, name="rename_conversation"),
    path("assistant/<uuid:conversation_id>/star/", views.star_conversation, name="star_conversation"),
    path("assistant/<uuid:conversation_id>/messages/<int:message_id>/delete/", views.delete_message, name="delete_message"),
    path("assistant/<uuid:conversation_id>/research/", views.research, name="research"),
    path("assistant/<uuid:conversation_id>/save-budget/", views.save_budget, name="save_budget"),
    path("assistant/<uuid:conversation_id>/save-plan/", views.save_plan, name="save_plan"),
]

