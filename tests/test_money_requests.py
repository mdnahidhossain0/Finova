import pytest
from django.core.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.money_requests.models import MoneyRequest
from apps.money_requests.services import create_request, respond
from apps.wallet.services import ensure_wallets


@pytest.mark.django_db
def test_accept_request_moves_funds_once():
    requester = User.objects.create_user(email="requester@example.com", password="password", is_verified=True)
    payer = User.objects.create_user(email="payer@example.com", password="password", is_verified=True)
    payer_account = ensure_wallets(payer)[0]
    payer_account.balance_minor = 1000
    payer_account.save(update_fields=("balance_minor",))
    request = create_request(requester=requester, payer=payer, amount_minor=250, currency="USDT")

    accepted = respond(request_id=request.id, actor=payer, accept=True)

    assert accepted.status == MoneyRequest.Status.ACCEPTED
    with pytest.raises(ValidationError):
        respond(request_id=request.id, actor=payer, accept=True)


@pytest.mark.django_db
def test_request_authorization_and_hourly_limit():
    requester = User.objects.create_user(email="requester@example.com", password="password", is_verified=True)
    payer = User.objects.create_user(email="payer@example.com", password="password", is_verified=True)
    request = create_request(requester=requester, payer=payer, amount_minor=1, currency="USDT")
    with pytest.raises(PermissionDenied):
        respond(request_id=request.id, actor=requester, accept=False)
    for _ in range(4):
        create_request(requester=requester, payer=payer, amount_minor=1, currency="USDT")
    with pytest.raises(ValidationError):
        create_request(requester=requester, payer=payer, amount_minor=1, currency="USDT")
