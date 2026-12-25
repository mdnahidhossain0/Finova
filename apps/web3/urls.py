from django.urls import path

from . import views

app_name = "web3"

urlpatterns = [
    path("web3/", views.wallet_app, name="wallet"),
    path("web3/rpc/<int:chain_id>/", views.rpc_proxy, name="rpc"),
]
