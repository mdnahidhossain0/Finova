"""Token encryption at rest, reusing the AI gateway's versioned AES-256-GCM keys.

Each token is bound (as associated data) to its connection, owner, provider and field, so a
ciphertext copied to another row or column fails to decrypt.
"""

from types import SimpleNamespace

from apps.ai_gateway.services import decrypt_credential, encrypt_credential

ACCESS = "access"
REFRESH = "refresh"


def _aad(connection, field):
    return f"connector:{connection.pk}:{connection.owner_id}:{connection.provider}:{field}"


def seal_tokens(connection, *, access_token, refresh_token=""):
    """Encrypt both tokens with the active key version and store them on the (unsaved) connection."""
    version, nonce, ciphertext = encrypt_credential(_aad(connection, ACCESS), access_token)
    connection.access_token_nonce, connection.access_token_ciphertext = nonce, ciphertext
    connection.key_version = version
    if refresh_token:
        _, refresh_nonce, refresh_ciphertext = encrypt_credential(_aad(connection, REFRESH), refresh_token)
        connection.refresh_token_nonce, connection.refresh_token_ciphertext = refresh_nonce, refresh_ciphertext
    else:
        connection.refresh_token_nonce, connection.refresh_token_ciphertext = b"", b""


def open_token(connection, field):
    ciphertext = bytes(connection.access_token_ciphertext if field == ACCESS else connection.refresh_token_ciphertext)
    nonce = bytes(connection.access_token_nonce if field == ACCESS else connection.refresh_token_nonce)
    if not ciphertext:
        return ""
    return decrypt_credential(SimpleNamespace(
        key_version=connection.key_version, credential_nonce=nonce,
        credential_ciphertext=ciphertext, name=_aad(connection, field),
    ))


def wipe_tokens(connection):
    connection.access_token_ciphertext = connection.access_token_nonce = b""
    connection.refresh_token_ciphertext = connection.refresh_token_nonce = b""
    connection.token_expires_at = None
