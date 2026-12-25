import base64
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, ValidationError


def _key():
    encoded = settings.KYC_DATA_KEY
    if not encoded:
        raise ImproperlyConfigured("KYC data encryption key is not configured.")
    try:
        key = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc:
        raise ImproperlyConfigured("KYC data encryption key is invalid.") from exc
    if len(key) != 32:
        raise ImproperlyConfigured("KYC data encryption key must be 32 bytes.")
    return key


def encrypt_document_number(*, user_id, document_number):
    normalized = document_number.strip().upper()
    if len(normalized) < 4:
        raise ValidationError("Document number must contain at least four characters.")
    nonce = os.urandom(12)
    ciphertext = AESGCM(_key()).encrypt(nonce, normalized.encode(), str(user_id).encode())
    return nonce, ciphertext, normalized[-4:]


def decrypt_document_number(verification):
    return AESGCM(_key()).decrypt(
        bytes(verification.document_number_nonce),
        bytes(verification.document_number_ciphertext),
        str(verification.user_id).encode(),
    ).decode()
