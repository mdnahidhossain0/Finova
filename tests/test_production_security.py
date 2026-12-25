import base64
import json
from decimal import Decimal
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, close_old_connections, transaction
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.forms import IdentityVerificationForm, ProfileForm
from apps.ai_gateway.client import generate, minimize_prompt
from apps.ai_gateway.services import save_provider
from apps.assistant.models import Conversation, Message
from apps.assistant.services import delete_message, parse_model_response, respond_to_message
from apps.assistant.services import generate_response
from apps.audit.services import redact_metadata
from apps.wallet.models import LedgerEntry, LedgerTransaction, WalletAccount
from apps.wallet.services import ensure_wallets, post_transfer
from apps.wallet.intelligence import assess_external_transaction
from apps.wallet.networks import is_valid_address
from apps.wallet.models import RiskAddress


pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture(autouse=True)
def clean_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def parties():
    users = get_user_model()
    sender = users.objects.create_user(email="safe-sender@example.com", password="Safe-password-9!", is_verified=True)
    recipient = users.objects.create_user(email="safe-recipient@example.com", password="Safe-password-9!", is_verified=True)
    ensure_wallets(sender)
    ensure_wallets(recipient)
    WalletAccount.objects.filter(owner=sender, currency="USDT").update(balance_minor=200_000)
    return sender, recipient


def transfer(parties, key="security-test", amount=100):
    return post_transfer(
        sender=parties[0], recipient=parties[1], amount_minor=amount,
        currency="USDT", idempotency_key=key, step_up_verified=True,
    )


def test_concurrent_transfers_cannot_exceed_daily_limit(parties):
    barrier = Barrier(2)

    def attempt(index):
        close_old_connections()
        try:
            barrier.wait(timeout=5)
            transfer(parties, key=f"concurrent-{index}", amount=60_000)
            return "posted"
        except ValidationError as exc:
            assert "Daily transfer limit" in str(exc)
            return "blocked"
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, range(2)))
    assert sorted(results) == ["blocked", "posted"]
    assert WalletAccount.objects.get(owner=parties[0], currency="USDT").balance_minor == 140_000


def test_database_rejects_unbalanced_posting(parties):
    wallet = WalletAccount.objects.get(owner=parties[0], currency="USDT")
    with pytest.raises(IntegrityError, match="must balance"):
        with transaction.atomic():
            posting = LedgerTransaction.objects.create(transaction_type="TRANSFER", idempotency_key="unbalanced")
            LedgerEntry.objects.create(transaction=posting, account=wallet, direction="DEBIT", amount_minor=100, currency="USDT")
    assert not LedgerTransaction.objects.filter(idempotency_key="unbalanced").exists()


def test_database_seals_posted_history_against_changes_and_append(parties):
    item = transfer(parties)
    posting = item.ledger_transaction
    posting.refresh_from_db()
    assert posting.sealed
    with pytest.raises(IntegrityError, match="immutable"):
        LedgerEntry.objects.filter(transaction=posting).update(amount_minor=999)
    with pytest.raises(IntegrityError, match="posting transaction"):
        LedgerEntry.objects.create(
            transaction=posting, account=WalletAccount.objects.get(owner=parties[0], currency="USDT"),
            direction="DEBIT", amount_minor=100, currency="USDT",
        )
    with pytest.raises(IntegrityError, match="immutable"):
        LedgerTransaction.objects.filter(pk=posting.pk).update(reference="changed")


@override_settings(KYC_ENFORCEMENT_ENABLED=True)
def test_direct_service_calls_cannot_bypass_kyc(parties):
    with pytest.raises(PermissionDenied, match="KYC"):
        transfer(parties)
    assert not LedgerTransaction.objects.exists()


def test_deactivation_is_rechecked_even_for_cached_user_objects(parties):
    get_user_model().objects.filter(pk=parties[1].pk).update(is_active=False)
    with pytest.raises(PermissionDenied, match="active account"):
        transfer(parties)


def test_frozen_wallet_blocks_posting(parties):
    WalletAccount.objects.filter(owner=parties[1], currency="USDT").update(is_active=False)
    with pytest.raises(PermissionDenied, match="wallets must be active"):
        transfer(parties)


def test_boolean_amount_and_empty_idempotency_key_are_rejected(parties):
    with pytest.raises(ValidationError):
        transfer(parties, amount=True)
    with pytest.raises(ValidationError, match="idempotency"):
        transfer(parties, key="")


def test_case_insensitive_email_is_enforced_by_database_and_login(client):
    user = get_user_model().objects.create_user(email="Mixed@Example.COM", password="Safe-password-9!")
    assert user.email == "mixed@example.com"
    with pytest.raises(IntegrityError):
        get_user_model().objects.create(email="MIXED@example.com")
    response = client.post(reverse("accounts:login"), {"username": "MIXED@EXAMPLE.COM", "password": "Safe-password-9!"})
    assert response.status_code == 302


@override_settings(RATE_LIMIT_ENABLED=True)
def test_login_attempts_are_throttled_without_logging_identity(client):
    for _ in range(10):
        assert client.post(reverse("accounts:login"), {"username": "throttle@example.com", "password": "wrong"}).status_code == 200
    response = client.post(reverse("accounts:login"), {"username": "THROTTLE@EXAMPLE.COM", "password": "wrong"})
    assert response.status_code == 429
    assert int(response["Retry-After"]) > 0
    assert b"throttle@example.com" not in response.content


def test_state_changes_require_csrf_and_private_pages_are_not_cached(parties):
    client = Client(enforce_csrf_checks=True)
    client.force_login(parties[0])
    response = client.post(reverse("wallet:transfer_new"), {"amount": "1.00"})
    assert response.status_code == 403
    assert b"Refresh and try again" in response.content
    dashboard = client.get(reverse("dashboard"))
    assert "no-store" in dashboard["Cache-Control"]


def test_valid_same_origin_login_works_and_null_origin_is_rejected(parties):
    client = Client(enforce_csrf_checks=True)
    client.get(reverse("accounts:login"))
    token = client.cookies["csrftoken"].value
    data = {"username": parties[0].email, "password": "Safe-password-9!", "csrfmiddlewaretoken": token}
    with override_settings(DEBUG=True):
        response = client.post(reverse("accounts:register"), data, HTTP_ORIGIN="null")
    assert response.status_code == 403
    assert b"Open the registration page directly in a normal browser tab" in response.content
    assert b"http://testserver/accounts/register/" in response.content
    response = client.post(reverse("accounts:login"), data, HTTP_ORIGIN="http://testserver")
    assert response.status_code == 302
    assert response.wsgi_request.user.is_authenticated


def test_local_login_accepts_opaque_origin_only_with_valid_csrf_token(parties):
    from django.conf import settings

    middleware = [
        "security.csrf.LocalCsrfViewMiddleware"
        if item == "django.middleware.csrf.CsrfViewMiddleware"
        else item
        for item in settings.MIDDLEWARE
    ]
    with override_settings(MIDDLEWARE=middleware):
        client = Client(enforce_csrf_checks=True)
        client.get(reverse("accounts:login"))
        token = client.cookies["csrftoken"].value
        data = {"username": parties[0].email, "password": "Safe-password-9!", "csrfmiddlewaretoken": "invalid"}
        response = client.post(reverse("accounts:login"), data, HTTP_ORIGIN="null")
        assert response.status_code == 403

        data["csrfmiddlewaretoken"] = token
        response = client.post(reverse("accounts:login"), data, HTTP_ORIGIN="null")

    assert response.status_code == 302
    assert response.wsgi_request.user.is_authenticated


def test_kyc_form_rejects_future_dates_and_unknown_country():
    form = IdentityVerificationForm(data={
        "legal_name": "Test User", "date_of_birth": timezone.localdate().isoformat(),
        "country_code": "ZZ", "document_type": "PASSPORT", "document_number": "TEST1234", "consent": True,
    })
    assert not form.is_valid()
    assert "country_code" in form.errors and "date_of_birth" in form.errors


def test_profile_rejects_unknown_timezone(parties):
    form = ProfileForm(data={"display_name": "Test", "country": "", "timezone": "Not/AZone"}, instance=parties[0].profile)
    assert not form.is_valid() and "timezone" in form.errors


def test_audit_redaction_removes_nested_secrets():
    assert redact_metadata({"headers": {"Authorization": "secret", "Cookie": "private"}, "API_KEY": "secret", "safe": ["OK"]}) == {"headers": {}, "safe": ["OK"]}


@pytest.mark.parametrize("invalid", [
    {"content": "", "intent": "PURCHASE"},
    {"content": "Reply", "intent": "PURCHASE", "requirements": {"amount": {"secret": "value"}}},
    {"content": "Reply", "intent": "PURCHASE", "proposed_action": ["TRANSFER"]},
    {"content": "Reply", "intent": "PURCHASE", "executed_action": "TRANSFER"},
])
def test_malformed_model_output_is_rejected(invalid):
    with pytest.raises(ValueError):
        parse_model_response(json.dumps(invalid))


def test_deleting_questions_does_not_reset_clarification_limit(parties):
    conversation = Conversation.objects.create(owner=parties[0], title="Camera", intent="PURCHASE")
    respond_to_message(conversation=conversation, content="I need a camera")
    respond_to_message(conversation=conversation, content="100 USD")
    for message in Message.objects.filter(conversation=conversation, role="ASSISTANT"):
        delete_message(message=message, actor=parties[0])
    conversation.refresh_from_db()
    response = respond_to_message(conversation=conversation, content="Travel photography")
    assert response.proposed_action == "START_RESEARCH"
    assert "?" not in response.content


def test_prompt_minimization_removes_account_identifiers():
    prompt = minimize_prompt("Email private@example.com transfer AW-1234567890ABCDEF card 4242424242424242")
    assert "private@example.com" not in prompt
    assert "AW-1234567890ABCDEF" not in prompt
    assert "4242424242424242" not in prompt


@override_settings(OLLAMA_ENABLED=True)
def test_long_conversations_keep_the_current_request_in_the_model_prompt(parties, monkeypatch):
    conversation = Conversation.objects.create(owner=parties[0], title="Camera", intent="PURCHASE", requirements={f"fact{i}": "v" * 500 for i in range(20)})
    for _ in range(12):
        Message.objects.create(conversation=conversation, role="USER", content="Historical detail " * 400)
    captured = {}

    def fake_generate(prompt):
        captured["prompt"] = prompt
        return '{"content":"I can research this.","intent":"PURCHASE","requirements":{},"proposed_action":"START_RESEARCH"}'

    monkeypatch.setattr("apps.ai_gateway.ollama.generate", fake_generate)
    generate_response("CURRENT REQUEST: compare mirrorless cameras", conversation)
    assert captured["prompt"].endswith("CURRENT REQUEST: compare mirrorless cameras")
    assert len(captured["prompt"]) <= 12_000


def test_address_validation_checks_checksum_and_network():
    ton = "EQDKbjIcfM6ezt8KjKJJLshZJJSqX7XOA4ff-W72r5gqPrHF"
    tron = "TJRabPrwbZy45sbavfcjinPJC18kjpRTv8"
    assert is_valid_address("TON", ton)
    assert not is_valid_address("TRON", tron)
    assert not is_valid_address("TON", ton[:-1] + "A")
    assert not is_valid_address("TON", "kQDKbjIcfM6ezt8KjKJJLshZJJSqX7XOA4ff-W72r5gqPgpP")


def test_ton_watchlist_matches_equivalent_raw_and_friendly_addresses():
    RiskAddress.objects.create(
        network="TON", address="0:ca6e321c7cce9ecedf0a8ca2492ec8592494aa5fb5ce0387dff96ef6af982a3e",
        risk_level="HIGH", reason="Known risky destination.",
    )
    result = assess_external_transaction(
        network="TON", destination="UQDKbjIcfM6ezt8KjKJJLshZJJSqX7XOA4ff-W72r5gqPuwA", amount=Decimal("10"),
    )
    assert result["status"] == "BLOCKED"
    assert any(finding["title"] == "High-risk address match" for finding in result["findings"])


@override_settings(
    AI_PROVIDER_CONFIG_NAME="production-ai", AI_CREDENTIAL_ACTIVE_KEY_VERSION="1",
    AI_CREDENTIAL_KEYS={"1": base64.b64encode(b"a" * 32).decode()},
)
def test_saved_provider_is_used_with_storage_disabled_and_no_financial_context(monkeypatch):
    admin = get_user_model().objects.create_superuser(email="ai-admin@example.com", password="Safe-password-9!")
    save_provider(actor=admin, name="production-ai", provider="OPENAI", model_name="configured-model", credential="test-api-key", enabled=True)
    captured = {}

    def fake_post(url, **kwargs):
        captured.update(url=url, **kwargs)
        return {"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": '{"content":"Which camera?","intent":"PURCHASE","requirements":{},"proposed_action":null}'}]}]}

    monkeypatch.setattr("apps.ai_gateway.client.post_json", fake_post)
    response = generate("Find a camera for private@example.com")
    assert "Which camera?" in response
    assert captured["payload"]["store"] is False
    assert "private@example.com" not in captured["payload"]["input"]
    assert captured["payload"]["text"]["format"]["strict"] is True
