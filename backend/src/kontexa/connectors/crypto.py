"""Cryptographic utilities for encrypting and decrypting OAuth tokens at rest using AES-GCM."""

import base64
import hashlib
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from kontexa.core.config import settings as default_settings


def _derive_aes_key(key_material: str) -> bytes:
    """Derive a fixed 256-bit (32 bytes) key from arbitrary secret material using SHA-256."""
    return hashlib.sha256(key_material.encode("utf-8")).digest()


def encrypt_token(plain_token: str, key_material: str | None = None) -> str:
    """Encrypt a secret token using AES-256-GCM authenticated encryption.

    Output format: base64(12-byte nonce + ciphertext + 16-byte auth tag)
    """
    key_str = key_material or default_settings.connector_encryption_key
    key = _derive_aes_key(key_str)
    aesgcm = AESGCM(key)
    nonce = os.urandom(12)  # 96-bit standard nonce for GCM
    ciphertext = aesgcm.encrypt(nonce, plain_token.encode("utf-8"), None)
    return base64.b64encode(nonce + ciphertext).decode("utf-8")


def decrypt_token(encrypted_token: str, key_material: str | None = None) -> str:
    """Decrypt and verify an AES-256-GCM encrypted token.

    Raises:
        ValueError: If ciphertext is corrupted, truncated, or authentication tag fails.
    """
    try:
        raw_bytes = base64.b64decode(encrypted_token.encode("utf-8"))
        if len(raw_bytes) < 28:  # 12 nonce + 16 tag minimum
            raise ValueError("Encrypted token payload is truncated or invalid.")

        nonce = raw_bytes[:12]
        ciphertext = raw_bytes[12:]

        key_str = key_material or default_settings.connector_encryption_key
        key = _derive_aes_key(key_str)
        aesgcm = AESGCM(key)

        decrypted_bytes = aesgcm.decrypt(nonce, ciphertext, None)
        return decrypted_bytes.decode("utf-8")
    except Exception as e:
        raise ValueError(f"Failed to decrypt connector token: {e}") from e
