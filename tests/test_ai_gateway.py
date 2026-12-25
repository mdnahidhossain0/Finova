import base64
import os

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import override_settings

from apps.ai_gateway.models import AIProviderConfig
from apps.ai_gateway.services import decrypt_credential, save_provider


pytestmark = pytest.mark.django_db
KEY = base64.b64encode(os.urandom(32)).decode()


@override_settings(
    AI_CREDENTIAL_KEYS={"1": KEY},
    AI_CREDENTIAL_ACTIVE_KEY_VERSION="1",
    AI_PROVIDER_HOST_ALLOWLIST={"models.example.com"},
)
def test_superadmin_stores_encrypted_credential_and_allowlisted_url():
    admin = get_user_model().objects.create_superuser(email="admin@example.com", password="test")
    config = save_provider(
        actor=admin,
        name="research",
        provider=AIProviderConfig.Provider.OPENAI_COMPATIBLE,
        model_name="safe-model",
        credential="top-secret",
        base_url="https://models.example.com/v1",
        enabled=True,
    )
    assert b"top-secret" not in bytes(config.credential_ciphertext)
    assert decrypt_credential(config) == "top-secret"


@override_settings(
    AI_CREDENTIAL_KEYS={"1": KEY},
    AI_CREDENTIAL_ACTIVE_KEY_VERSION="1",
    AI_PROVIDER_HOST_ALLOWLIST={"models.example.com"},
)
def test_provider_configuration_rejects_non_admin_and_unlisted_url():
    user = get_user_model().objects.create_user(email="user@example.com", password="test")
    with pytest.raises(PermissionDenied):
        save_provider(actor=user, name="bad", provider="OPENAI", model_name="x", credential="secret")
    admin = get_user_model().objects.create_superuser(email="admin@example.com", password="test")
    with pytest.raises(ValidationError, match="allowlisted"):
        save_provider(
            actor=admin,
            name="bad-url",
            provider="OPENAI_COMPATIBLE",
            model_name="x",
            credential="secret",
            base_url="http://127.0.0.1:8000/v1",
        )
