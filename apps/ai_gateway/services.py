import base64
import os
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, PermissionDenied, ValidationError

from .models import AIProviderConfig


def _active_key():
    version = settings.AI_CREDENTIAL_ACTIVE_KEY_VERSION
    if not isinstance(settings.AI_CREDENTIAL_KEYS, dict):
        raise ImproperlyConfigured("AI credential keys must be a versioned key mapping.")
    encoded = settings.AI_CREDENTIAL_KEYS.get(version)
    if not version or not encoded:
        raise ImproperlyConfigured("AI credential encryption key is not configured.")
    try:
        key = base64.b64decode(encoded, validate=True)
    except (TypeError, ValueError) as exc:
        raise ImproperlyConfigured("AI credential encryption key is invalid.") from exc
    if len(key) != 32:
        raise ImproperlyConfigured("AI credential encryption key must be 32 bytes.")
    return version, key


def validate_base_url(provider, base_url):
    if provider != AIProviderConfig.Provider.OPENAI_COMPATIBLE:
        return ""
    parsed = urlsplit(base_url)
    allowed_hosts = settings.AI_PROVIDER_HOST_ALLOWLIST
    if parsed.scheme != "https" or not parsed.hostname or parsed.hostname not in allowed_hosts:
        raise ValidationError("Compatible provider URL is not allowlisted.")
    if parsed.username or parsed.password or parsed.fragment or parsed.query or parsed.port not in (None, 443):
        raise ValidationError("Compatible provider URL contains forbidden components.")
    return base_url.rstrip("/")


def save_provider(*, actor, name, provider, model_name, credential, base_url="", enabled=False):
    if not actor.is_superuser:
        raise PermissionDenied("Only a superadmin can configure AI providers.")
    if provider not in AIProviderConfig.Provider.values or not credential:
        raise ValidationError("Provider and credential are required.")
    if not name.strip() or not model_name.strip() or len(credential) > 4096:
        raise ValidationError("A name, model, and valid API key are required.")
    version, nonce, ciphertext = encrypt_credential(name, credential)
    config, _ = AIProviderConfig.objects.update_or_create(
        name=name,
        defaults={
            "provider": provider,
            "model_name": model_name,
            "base_url": validate_base_url(provider, base_url),
            "credential_ciphertext": ciphertext,
            "credential_nonce": nonce,
            "key_version": version,
            "enabled": enabled,
            "created_by": actor,
        },
    )
    return config


def encrypt_credential(name, credential):
    if not credential:
        raise ValidationError("Credential is required.")
    version, key = _active_key()
    nonce = os.urandom(12)
    return version, nonce, AESGCM(key).encrypt(nonce, credential.encode(), name.encode())


def decrypt_credential(config):
    encoded = settings.AI_CREDENTIAL_KEYS.get(config.key_version)
    if not encoded:
        raise ImproperlyConfigured("The provider credential key version is unavailable.")
    key = base64.b64decode(encoded, validate=True)
    return AESGCM(key).decrypt(
        bytes(config.credential_nonce),
        bytes(config.credential_ciphertext),
        config.name.encode(),
    ).decode()

