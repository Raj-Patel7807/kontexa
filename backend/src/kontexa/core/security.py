"""Cryptographic utilities for password hashing and secure token generation."""

import base64
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import time
import urllib.parse
from typing import Any

# PBKDF2 parameters (OWASP 2023 guidance for PBKDF2-HMAC-SHA256). Hashes store their own
# iteration count, so older hashes with fewer iterations still verify.
PBKDF2_ALGORITHM = "sha256"
PBKDF2_ITERATIONS = 600_000
SALT_BYTES = 16


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 with a unique random salt."""
    salt = os.urandom(SALT_BYTES)
    dk = hashlib.pbkdf2_hmac(
        PBKDF2_ALGORITHM,
        password.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
    )
    return f"pbkdf2:{PBKDF2_ALGORITHM}:{PBKDF2_ITERATIONS}:{salt.hex()}:{dk.hex()}"


def verify_password(password: str, hashed_password: str) -> bool:
    """Verify plaintext password matches stored PBKDF2 hash using constant-time comparison."""
    try:
        parts = hashed_password.split(":")
        if len(parts) != 5 or parts[0] != "pbkdf2":
            return False
        algorithm = parts[1]
        iterations = int(parts[2])
        salt = bytes.fromhex(parts[3])
        expected_dk = bytes.fromhex(parts[4])

        computed_dk = hashlib.pbkdf2_hmac(
            algorithm,
            password.encode("utf-8"),
            salt,
            iterations,
        )
        return hmac.compare_digest(computed_dk, expected_dk)
    except Exception:
        return False


def generate_session_token() -> str:
    """Generate a high-entropy URL-safe random session token for browser cookie issuance."""
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    """Hash a session token with SHA-256 for secure database lookup and storage."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_csrf_token(session_id: str, secret_key: str) -> str:
    """Generate a cryptographically signed double-submit CSRF token tied to the session ID."""
    nonce = secrets.token_hex(16)
    signature = hmac.new(
        secret_key.encode("utf-8"),
        f"{session_id}:{nonce}".encode(),
        hashlib.sha256,
    ).hexdigest()
    return f"{nonce}.{signature}"


def verify_csrf_token(session_id: str, csrf_token: str, secret_key: str) -> bool:
    """Validate that the submitted CSRF token carries a valid signature for the active session."""
    try:
        parts = csrf_token.split(".")
        if len(parts) != 2:
            return False
        nonce, signature = parts[0], parts[1]
        expected_signature = hmac.new(
            secret_key.encode("utf-8"),
            f"{session_id}:{nonce}".encode(),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(signature, expected_signature)
    except Exception:
        return False


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    return base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4))


def sign_payload(data: dict[str, Any], secret: str, ttl_seconds: int) -> str:
    """Encode data as a URL-safe, HMAC-signed value that expires after ttl_seconds."""
    payload = _b64url(json.dumps({**data, "exp": int(time.time()) + ttl_seconds}).encode())
    sig = hmac.new(secret.encode("utf-8"), payload.encode("ascii"), hashlib.sha256).digest()
    return f"{payload}.{_b64url(sig)}"


def read_signed_payload(value: str | None, secret: str) -> dict[str, Any] | None:
    """Return the data of a value made by sign_payload, or None if forged or expired."""
    if not value or "." not in value:
        return None
    payload, sig = value.rsplit(".", 1)
    expected = hmac.new(secret.encode("utf-8"), payload.encode("ascii"), hashlib.sha256).digest()
    try:
        if not hmac.compare_digest(expected, _b64url_decode(sig)):
            return None
        data = dict(json.loads(_b64url_decode(payload)))
    except (ValueError, TypeError):
        return None
    if int(data.get("exp", 0)) < time.time():
        return None
    return data


def validate_external_url(url: str) -> str:
    """Validate an outbound URL to prevent SSRF against internal or metadata endpoints.

    Allows only http/https schemes and rejects loopback, link-local, and private IP ranges.
    Raises ValueError if the URL is unsafe or malformed.
    """
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"Unsupported URL scheme '{parsed.scheme}'. Only http/https allowed.")
    if not parsed.hostname:
        raise ValueError("URL must include a valid hostname.")

    hostname = parsed.hostname.lower()
    if hostname in {"localhost", "localhost.localdomain"} or hostname.endswith(".local"):
        raise ValueError(f"Access to internal hostname '{hostname}' is forbidden.")

    try:
        ip = ipaddress.ip_address(hostname)
    except ValueError:
        # Hostname is a domain name, not a literal IP address
        return url

    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
        raise ValueError(f"Access to non-public IP address '{ip}' is forbidden.")

    return url
