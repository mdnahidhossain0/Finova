from django.urls import path

from . import views

app_name = "agent"
urlpatterns = [
    path("assistant/tasks/", views.index, name="index"),
    path("assistant/tasks/notifications/read/", views.notifications_read, name="notifications_read"),
    path("assistant/tasks/<uuid:task_id>/", views.detail, name="detail"),
    path("assistant/tasks/<uuid:task_id>/progress/", views.progress, name="progress"),
    path("assistant/tasks/<uuid:task_id>/run/", views.run_view, name="run"),
    path("assistant/tasks/<uuid:task_id>/cancel/", views.cancel_view, name="cancel"),
    path("assistant/tasks/<uuid:task_id>/approvals/<uuid:approval_id>/approve/", views.approve_view, name="approve"),
    path("assistant/tasks/<uuid:task_id>/approvals/<uuid:approval_id>/decline/", views.reject_view, name="reject"),
    path("assistant/preferences/", views.preferences, name="preferences"),
    path("assistant/preferences/forget/", views.forget, name="forget"),
    path("assistant/cart/", views.cart, name="cart"),
    path("assistant/cart/<uuid:connection_id>/remove/", views.cart_remove, name="cart_remove"),
]
