"""Mobile API (/api/v1/): token auth, account, wallet, money requests and custody."""

import base64
import json
from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import Client
from django.utils import timezone

from apps.accounts.models import IdentityVerification
from apps.api.models import MobileSession
from apps.api.tokens import digest
from apps.audit.models import AuditEvent
from apps.money_requests.models import MoneyRequest
from apps.wallet.models import ChainWithdrawal, Transfer, WalletAccount
from apps.wallet.services import ensure_wallets

from .kyc_media import media

pytestmark = pytest.mark.django_db(transaction=True)

PASSWORD = "Mobile-api-pass-9"
POLYGON_ADDRESS = "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed"


class Api:
    """Small JSON client that sends a bearer token and never a session cookie."""

    def __init__(self, token=None):
        self.client = Client(HTTP_ACCEPT="application/json")
        self.token = token

    def _headers(self):
        return {"HTTP_AUTHORIZATION": f"Bearer {self.token}"} if self.token else {}

    def get(self, path, **params):
        return self.client.get(f"/api/v1/{path}", params, **self._headers())

    def send(self, method, path, body=None):
        return getattr(self.client, method)(
            f"/api/v1/{path}", data=json.dumps(body or {}), content_type="application/json", **self._headers()
        )

    def post(self, path, body=None):
        return self.send("post", path, body)


def make_user(email, *, balance_minor=0, verified=True, name="Test User"):
    user = get_user_model().objects.create_user(email=email, password=PASSWORD, is_verified=verified)
    user.profile.display_name = name
    user.profile.save()
    ensure_wallets(user)
    if balance_minor:
        WalletAccount.objects.filter(owner=user, currency="USDT").update(balance_minor=balance_minor)
    return user


def login(email, password=PASSWORD):
    response = Api().post("auth/login/", {"email": email, "password": password, "device_name": "Pixel test", "platform": "android"})
    assert response.status_code == 200, response.content
    return response.json()["tokens"]


def api_for(user):
    return Api(login(user.email)["access_token"])


@pytest.fixture
def sender():
    return make_user("api-sender@example.test", balance_minor=50_000, name="Sender Person")


@pytest.fixture
def recipient():
    return make_user("api-recipient@example.test", name="Recipient Person")


# Authentication


def test_login_returns_tokens_and_stores_only_digests(sender):
    tokens = login(sender.email)
    session = MobileSession.objects.get(user=sender)

    assert tokens["access_token"].startswith("fna_") and tokens["refresh_token"].startswith("fnr_")
    assert session.access_token_hash == digest(tokens["access_token"])
    assert session.refresh_token_hash == digest(tokens["refresh_token"])
    assert tokens["access_token"] not in json.dumps(list(MobileSession.objects.values()), default=str)
    assert session.platform == "android" and session.device_name == "Pixel test"
    assert AuditEvent.objects.filter(actor=sender, action="api.session_created").exists()


def test_login_rejects_bad_credentials_without_detail(sender):
    response = Api().post("auth/login/", {"email": sender.email, "password": "wrong-password"})
    unknown = Api().post("auth/login/", {"email": "nobody@example.test", "password": "wrong-password"})

    assert response.status_code == unknown.status_code == 401
    assert response.json() == unknown.json()
    assert response.json()["error"]["code"] == "invalid_credentials"


def test_me_requires_bearer_token_and_ignores_session_cookie(client, sender):
    client.force_login(sender)

    response = client.get("/api/v1/me/")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_me_returns_profile_without_internal_ids(sender):
    body = api_for(sender).get("me/").json()["user"]

    assert body["email"] == sender.email
    assert body["name"] == "Sender Person"
    assert body["transfer_key"] == sender.profile.transfer_key
    assert body["kyc"]["status"] == "NOT_SUBMITTED"
    assert body["can_move_money"] is True
    assert "id" not in body and "pk" not in body


def test_expired_access_token_is_rejected(sender):
    api = api_for(sender)
    MobileSession.objects.filter(user=sender).update(access_expires_at=timezone.now() - timedelta(seconds=1))

    assert api.get("me/").status_code == 401


def test_refresh_rotates_tokens_and_reuse_revokes_the_session(sender):
    first = login(sender.email)
    response = Api().post("auth/refresh/", {"refresh_token": first["refresh_token"]})
    assert response.status_code == 200
    second = response.json()["tokens"]
    assert second["refresh_token"] != first["refresh_token"]
    assert Api(first["access_token"]).get("me/").status_code == 401
    assert Api(second["access_token"]).get("me/").status_code == 200

    replay = Api().post("auth/refresh/", {"refresh_token": first["refresh_token"]})

    assert replay.status_code == 401
    session = MobileSession.objects.get(user=sender)
    assert session.revoke_reason == "refresh_reuse"
    assert Api(second["access_token"]).get("me/").status_code == 401
    assert Api().post("auth/refresh/", {"refresh_token": second["refresh_token"]}).status_code == 401


def test_password_change_signs_out_every_device(sender):
    api = api_for(sender)
    tokens = login(sender.email)
    sender.set_password("Another-new-pass-9")
    sender.save()

    assert api.get("me/").status_code == 401
    assert Api().post("auth/refresh/", {"refresh_token": tokens["refresh_token"]}).status_code == 401


def test_logout_and_session_revocation(sender):
    api = api_for(sender)
    other = Api(login(sender.email)["access_token"])
    sessions = api.get("auth/sessions/").json()["results"]
    assert len(sessions) == 2 and sum(item["current"] for item in sessions) == 1
    other_id = next(item["id"] for item in sessions if not item["current"])

    assert api.send("delete", f"auth/sessions/{other_id}/").status_code == 200
    assert other.get("me/").status_code == 401
    assert api.post("auth/logout/").status_code == 200
    assert api.get("me/").status_code == 401


def test_session_revocation_is_owner_scoped(sender, recipient):
    login(recipient.email)
    session = MobileSession.objects.get(user=recipient)

    response = api_for(sender).send("delete", f"auth/sessions/{session.pk}/")

    assert response.status_code == 404
    assert MobileSession.objects.get(pk=session.pk).revoked_at is None


def test_register_creates_account_and_sends_verification(db):
    response = Api().post("auth/register/", {
        "name": "New Person", "email": "API-New@example.test",
        "password": "A-strong-pass-9876", "password_confirm": "A-strong-pass-9876",
    })

    assert response.status_code == 201
    body = response.json()
    assert body["user"]["email"] == "api-new@example.test"
    assert body["user"]["is_verified"] is False
    assert body["tokens"]["access_token"]
    assert len(mail.outbox) == 1 and "verify" in mail.outbox[0].body.lower()


def test_register_reports_errors_with_api_field_names(sender):
    response = Api().post("auth/register/", {"name": "X", "email": sender.email, "password": "short", "password_confirm": "other"})

    assert response.status_code == 400
    fields = response.json()["error"]["fields"]
    assert "email" in fields and "password_confirm" in fields
    assert "password1" not in fields and "password2" not in fields


def test_password_reset_does_not_reveal_accounts(sender):
    known = Api().post("auth/password-reset/", {"email": sender.email})
    unknown = Api().post("auth/password-reset/", {"email": "nobody@example.test"})

    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    assert len(mail.outbox) == 1 and "/accounts/reset/" in mail.outbox[0].body


def test_errors_use_one_json_shape():
    api = Api()
    assert api.get("nope/").json()["error"]["code"] == "not_found"
    assert api.get("auth/login/").status_code == 405
    raw = api.client.post("/api/v1/auth/login/", data="email=a", content_type="application/x-www-form-urlencoded")
    assert raw.status_code == 415
    bad = api.client.post("/api/v1/auth/login/", data="{", content_type="application/json")
    assert bad.json()["error"]["code"] == "invalid_json"


def test_meta_is_public():
    body = Api().get("meta/").json()
    assert body["api_version"] == "1" and body["custody_networks"] == []


def test_login_rate_limit_returns_api_error(settings, sender):
    settings.RATE_LIMIT_ENABLED = True
    cache.clear()
    try:
        statuses = [Api().post("auth/login/", {"email": sender.email, "password": "wrong"}).status_code for _ in range(11)]
        last = Api().post("auth/login/", {"email": sender.email, "password": "wrong"})
    finally:
        cache.clear()

    assert statuses[:10] == [401] * 10 and statuses[10] == 429
    assert last.json()["error"]["code"] == "rate_limited"
    assert last["Retry-After"]


# Account


def test_profile_update_validates_like_the_web_form(sender):
    api = api_for(sender)
    bad = api.send("patch", "me/", {"timezone": "Mars/Base"})
    good = api.send("patch", "me/", {"name": "Renamed", "timezone": "Asia/Dhaka"})

    assert bad.status_code == 400 and "timezone" in bad.json()["error"]["fields"]
    assert good.status_code == 200
    assert good.json()["user"]["name"] == "Renamed" and good.json()["user"]["timezone"] == "Asia/Dhaka"


def kyc_upload(api, document_type="PASSPORT", consent="true", **overrides):
    """Multipart KYC submission, as the mobile app sends it."""
    data = {
        "legal_name": "Sender Person", "date_of_birth": "1990-01-02", "country_code": "bd",
        "document_type": document_type, "document_number": "AB1234567", "consent": consent,
        **media(document_type), **overrides,
    }
    return api.client.post("/api/v1/kyc/", data, **api._headers())


def test_kyc_submission_is_encrypted_and_single(settings, sender):
    settings.KYC_DATA_KEY = base64.b64encode(b"k" * 32).decode()
    api = api_for(sender)

    created = kyc_upload(api)
    again = kyc_upload(api)

    assert created.status_code == 201, created.content
    assert created.json()["kyc"]["status"] == "PENDING" and created.json()["kyc"]["document_last4"] == "4567"
    assert again.status_code == 409
    verification = IdentityVerification.objects.get(user=sender)
    assert b"AB1234567" not in bytes(verification.document_number_ciphertext)
    assert sorted(verification.media.values_list("kind", flat=True)) == ["DOCUMENT_FRONT", "FACE_STILL", "FACE_VIDEO"]
    assert AuditEvent.objects.filter(actor=sender, action="kyc.submitted").exists()


def test_kyc_requires_consent_and_media(settings, sender):
    settings.KYC_DATA_KEY = base64.b64encode(b"k" * 32).decode()
    api = api_for(sender)
    no_consent = kyc_upload(api, consent="false")
    no_back = kyc_upload(api, document_type="NATIONAL_ID", document_back="")
    json_body = api.post("kyc/", {"legal_name": "A"})

    assert no_consent.status_code == 400 and "consent" in no_consent.json()["error"]["fields"]
    assert no_back.status_code == 400 and "document_back" in no_back.json()["error"]["fields"]
    assert json_body.status_code == 415
    assert not IdentityVerification.objects.filter(user=sender).exists()


def test_kyc_enforcement_blocks_money_actions_but_not_account_actions(settings, sender, recipient):
    settings.KYC_ENFORCEMENT_ENABLED = True
    api = api_for(sender)

    blocked = api.post("transfers/preview/", {"recipient_key": recipient.profile.transfer_key, "amount": "1.00"})

    assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "kyc_required"
    assert api.get("wallet/").status_code == 200
    assert api.send("patch", "me/", {"name": "Still allowed"}).status_code == 200
    assert api.get("me/").json()["user"]["can_move_money"] is False


def test_delete_account_needs_password_and_revokes_sessions(sender):
    api = api_for(sender)
    wrong = api.post("me/delete/", {"password": "wrong", "confirm": True})
    assert wrong.status_code == 403

    done = api.post("me/delete/", {"password": PASSWORD, "confirm": True})

    assert done.status_code == 200
    sender.refresh_from_db()
    assert not sender.is_active and sender.email.endswith("@anonymous.invalid")
    assert not MobileSession.objects.filter(user=sender, revoked_at__isnull=True).exists()
    assert api.get("me/").status_code == 401


def test_activity_lists_only_own_events(sender, recipient):
    api_for(recipient)
    results = api_for(sender).get("activity/").json()["results"]
    assert results and all(item["action"] for item in results)
    assert AuditEvent.objects.filter(actor=recipient).exists()
    assert len(results) == AuditEvent.objects.filter(actor=sender).count()


# Wallet and transfers


def test_wallet_overview(sender):
    body = api_for(sender).get("wallet/").json()
    assert body["wallet"]["available"] == {"minor": 50_000, "currency": "USDT", "display": "500.00"}
    assert body["transfer_limit"]["remaining"]["minor"] == 100_000


def preview(api, recipient, amount="12.34"):
    return api.post("transfers/preview/", {"recipient_key": recipient.profile.transfer_key, "amount": amount})


def test_transfer_needs_review_then_password(sender, recipient):
    api = api_for(sender)
    draft = preview(api, recipient).json()
    assert draft["recipient"] == {"name": "Recipient Person", "transfer_key": recipient.profile.transfer_key}
    assert draft["amount"]["minor"] == 1_234
    assert not Transfer.objects.exists()

    wrong = api.post("transfers/confirm/", {"draft_token": draft["draft_token"], "password": "wrong"})
    assert wrong.status_code == 403 and wrong.json()["error"]["code"] == "invalid_password"
    assert not Transfer.objects.exists()

    done = api.post("transfers/confirm/", {"draft_token": draft["draft_token"], "password": PASSWORD})
    replay = api.post("transfers/confirm/", {"draft_token": draft["draft_token"], "password": PASSWORD})

    assert done.status_code == replay.status_code == 201
    assert done.json()["transfer"]["id"] == replay.json()["transfer"]["id"]
    assert Transfer.objects.count() == 1
    assert WalletAccount.objects.get(owner=sender, currency="USDT").balance_minor == 50_000 - 1_234
    assert WalletAccount.objects.get(owner=recipient, currency="USDT").balance_minor == 1_234
    assert AuditEvent.objects.filter(actor=sender, action="transfer.posted").count() == 1


def test_transfer_preview_rejects_bad_input(sender, recipient):
    api = api_for(sender)
    assert preview(api, recipient, amount="9999.00").json()["error"]["fields"]["amount"]
    assert preview(api, sender).json()["error"]["fields"]["recipient_key"]
    tampered = api.post("transfers/preview/", {"recipient_key": recipient.profile.transfer_key, "amount": "1.00", "currency": "USD"})
    assert tampered.status_code == 400 and "currency" in tampered.json()["error"]["fields"]
    missing = api.post("transfers/preview/", {"recipient_key": "AW-NOPE", "amount": "1.00"})
    assert "recipient_key" in missing.json()["error"]["fields"]


def test_transfer_needs_verified_email(recipient):
    unverified = make_user("api-unverified@example.test", balance_minor=5_000, verified=False)
    response = preview(api_for(unverified), recipient)
    assert response.status_code == 403 and response.json()["error"]["code"] == "email_unverified"


def test_transfer_draft_is_bound_to_user_and_expires(sender, recipient):
    draft = preview(api_for(sender), recipient).json()["draft_token"]
    thief = api_for(recipient)
    stolen = thief.post("transfers/confirm/", {"draft_token": draft, "password": PASSWORD})
    assert stolen.status_code == 400 and stolen.json()["error"]["code"] == "draft_invalid"

    with patch("apps.api.drafts.DRAFT_MAX_AGE_SECONDS", -1):
        expired = api_for(sender).post("transfers/confirm/", {"draft_token": draft, "password": PASSWORD})
    assert expired.status_code == 410
    assert not Transfer.objects.exists()


def test_transfer_lists_are_owner_scoped_and_hide_emails(sender, recipient):
    api = api_for(sender)
    draft = preview(api, recipient).json()["draft_token"]
    transfer_id = api.post("transfers/confirm/", {"draft_token": draft, "password": PASSWORD}).json()["transfer"]["id"]
    outsider = api_for(make_user("api-outsider@example.test"))

    listed = api.get("transfers/").json()
    received = api_for(recipient).get("transfers/").json()["results"]
    ledger = api.get("wallet/ledger/").json()["results"]

    assert listed["total"] == 1 and listed["results"][0]["direction"] == "OUT"
    assert received[0]["direction"] == "IN"
    assert ledger[0]["direction"] == "DEBIT" and ledger[0]["amount"]["minor"] == 1_234
    assert recipient.email not in json.dumps(listed)
    assert outsider.get(f"transfers/{transfer_id}/").status_code == 404
    assert outsider.get("transfers/").json()["total"] == 0


# Money requests


def test_money_request_lifecycle(sender, recipient):
    requester = api_for(recipient)
    payer = api_for(sender)
    created = requester.post("money-requests/", {"payer_key": sender.profile.transfer_key, "amount": "5.00", "note": "Lunch"})
    assert created.status_code == 201
    request_id = created.json()["money_request"]["id"]

    incoming = payer.get("money-requests/", role="incoming").json()["results"]
    assert [item["id"] for item in incoming] == [request_id] and incoming[0]["can_respond"]
    assert payer.post(f"money-requests/{request_id}/accept/", {"password": "wrong"}).status_code == 403
    assert MoneyRequest.objects.get(pk=request_id).status == "PENDING"

    accepted = payer.post(f"money-requests/{request_id}/accept/", {"password": PASSWORD})

    assert accepted.status_code == 200
    assert accepted.json()["money_request"]["status"] == "ACCEPTED"
    assert WalletAccount.objects.get(owner=recipient, currency="USDT").balance_minor == 500


def test_money_request_only_payer_accepts_and_only_requester_cancels(sender, recipient):
    requester = api_for(recipient)
    payer = api_for(sender)
    request_id = requester.post("money-requests/", {"payer_key": sender.profile.transfer_key, "amount": "5.00"}).json()["money_request"]["id"]

    assert requester.post(f"money-requests/{request_id}/accept/", {"password": PASSWORD}).status_code == 403
    assert payer.post(f"money-requests/{request_id}/cancel/").status_code == 403
    assert api_for(make_user("api-third@example.test")).get(f"money-requests/{request_id}/").status_code == 404

    declined = payer.post(f"money-requests/{request_id}/decline/")
    assert declined.json()["money_request"]["status"] == "DECLINED"
    assert requester.post(f"money-requests/{request_id}/cancel/").status_code == 400


# Custody


def test_custody_stays_disabled_until_configured(sender):
    api = api_for(sender)
    overview = api.get("custody/").json()
    assert overview["enabled"] is False and all(not item["ready"] for item in overview["networks"])

    address = api.post("custody/deposit-address/", {"network": "POLYGON"})
    draft = api.post("custody/withdrawals/preview/", {
        "network": "POLYGON", "destination": POLYGON_ADDRESS, "amount": "5.00", "confirm_network": True,
    })

    assert address.status_code == 400
    assert draft.status_code == 200 and draft.json()["draft_token"] is None and draft.json()["custody_ready"] is False


@pytest.fixture
def custody_settings(settings):
    settings.FIREBLOCKS_ENABLED = True
    settings.FIREBLOCKS_API_KEY = "test-api-key"
    settings.FIREBLOCKS_SECRET_KEY = "test-secret"
    settings.FIREBLOCKS_WORKSPACE_ID = "workspace-1"
    settings.FIREBLOCKS_TREASURY_VAULT_ID = "treasury"
    settings.FIREBLOCKS_ASSET_IDS = {"TON": "TEST_USDT_TON", "POLYGON": "TEST_USDT_POLYGON"}
    return settings


def test_deposit_address_when_configured(custody_settings, sender):
    fake = MagicMock()
    fake.create_vault.return_value = {"id": "vault-1"}
    fake.activate_asset.return_value = {"address": POLYGON_ADDRESS}
    with patch("apps.wallet.custody.get_client", return_value=fake):
        response = api_for(sender).post("custody/deposit-address/", {"network": "POLYGON"})

    assert response.status_code == 201 and response.json()["address"] == POLYGON_ADDRESS


def test_withdrawal_needs_review_then_password(custody_settings, sender):
    api = api_for(sender)
    reviewed = api.post("custody/withdrawals/preview/", {
        "network": "POLYGON", "destination": POLYGON_ADDRESS, "amount": "20.00", "confirm_network": True,
    }).json()
    assert reviewed["assessment"]["status"] == "PASS" and reviewed["draft_token"]
    assert reviewed["total"]["minor"] == 2_000 + custody_settings.CUSTODY_WITHDRAWAL_FEE_MINOR

    with patch("apps.wallet.custody._enqueue_withdrawal") as enqueue:
        wrong = api.post("custody/withdrawals/confirm/", {"draft_token": reviewed["draft_token"], "password": "wrong"})
        done = api.post("custody/withdrawals/confirm/", {"draft_token": reviewed["draft_token"], "password": PASSWORD})
        replay = api.post("custody/withdrawals/confirm/", {"draft_token": reviewed["draft_token"], "password": PASSWORD})

    assert wrong.status_code == 403
    assert done.status_code == replay.status_code == 201
    assert done.json()["withdrawal"]["id"] == replay.json()["withdrawal"]["id"]
    assert ChainWithdrawal.objects.count() == 1 and enqueue.call_count == 1
    assert api.get("custody/withdrawals/").json()["total"] == 1


def test_withdrawal_preview_requires_network_confirmation(custody_settings, sender):
    response = api_for(sender).post("custody/withdrawals/preview/", {"network": "POLYGON", "destination": POLYGON_ADDRESS, "amount": "20.00"})
    assert response.status_code == 400 and "confirm_network" in response.json()["error"]["fields"]
