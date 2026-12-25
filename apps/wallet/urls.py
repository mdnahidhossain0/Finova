from django.urls import path

from . import views

app_name = "wallet"

urlpatterns = [
    path("wallet/", views.index, name="index"),
    path("ledger/", views.ledger, name="ledger"),
    path("send/", views.send, name="send"),
    path("send/external/", views.external_transfer, name="external_transfer"),
    path("send/external/confirm/", views.withdrawal_confirm, name="withdrawal_confirm"),
    path("send/external/<uuid:withdrawal_id>/", views.withdrawal_detail, name="withdrawal_detail"),
    path("webhooks/fireblocks/", views.fireblocks_webhook, name="fireblocks_webhook"),
    path("intelligence/", views.asset_intelligence, name="intelligence"),
    path("transfers/new/", views.transfer_new, name="transfer_new"),
    path("transfers/confirm/", views.transfer_confirm, name="transfer_confirm"),
    path("transfers/<uuid:transfer_id>/", views.transfer_detail, name="transfer_detail"),
]
