"""Security utilities: API key auth, webhook HMAC verification, and token encryption."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from typing import Optional

from cryptography.fernet import Fernet
from fastapi import Header, HTTPException, Request, status

from app.core.config import get_settings


def _derive_fernet_key(secret_key: str) -> bytes:
    digest = hashlib.sha256(secret_key.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a sensitive string (e.g., OAuth refresh token) using Fernet."""
    if not plaintext:
        return ""
    f = Fernet(_derive_fernet_key(get_settings().SECRET_KEY))
    return f.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a Fernet-encrypted secret string."""
    if not ciphertext:
        return ""
    f = Fernet(_derive_fernet_key(get_settings().SECRET_KEY))
    return f.decrypt(ciphertext.encode("utf-8")).decode("utf-8")


def verify_hmac_signature(payload: bytes, signature: str, secret: str) -> bool:
    """Verify SHA-256 HMAC webhook signature."""
    if not signature or not secret:
        return False
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    provided = signature.removeprefix("sha256=")
    return hmac.compare_digest(expected, provided)


async def require_internal_or_admin(
    request: Request,
    x_internal_api_key: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
) -> str:
    """Authenticate internal services or admin dashboard requests."""
    settings = get_settings()

    if x_internal_api_key and secrets.compare_digest(x_internal_api_key, settings.INTERNAL_API_KEY):
        return "internal"

    if authorization:
        if authorization.startswith("Bearer "):
            token = authorization.removeprefix("Bearer ").strip()
            if secrets.compare_digest(token, settings.INTERNAL_API_KEY):
                return "bearer"
        elif authorization.startswith("Basic "):
            try:
                decoded = base64.b64decode(authorization.removeprefix("Basic ").strip()).decode("utf-8")
                username, password = decoded.split(":", 1)
                if (
                    secrets.compare_digest(username, settings.ADMIN_USERNAME)
                    and secrets.compare_digest(password, settings.ADMIN_PASSWORD)
                ):
                    return f"admin:{username}"
            except Exception:
                pass

    # Allow unauthenticated access only in test mode if explicitly flagged on app.state
    if getattr(request.app.state, "disable_auth_for_tests", False):
        return "test"

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing authentication credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
