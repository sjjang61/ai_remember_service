"""민감 컬럼(🔒) 애플리케이션 레벨 AES-GCM 암호화 (CLAUDE.md 10, 13)."""

from __future__ import annotations

import base64
import hashlib
import os
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import Text
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator

from app.core.config import get_settings

_PREFIX = "v1:"


def _key() -> bytes:
    settings = get_settings()
    raw = settings.data_encryption_key
    if raw:
        key = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
        if len(key) != 32:
            raise ValueError("DATA_ENCRYPTION_KEY must decode to 32 bytes")
        return key
    if not settings.is_local:
        raise RuntimeError("DATA_ENCRYPTION_KEY is required outside local/test")
    # 로컬 개발 전용: SECRET_KEY에서 유도 (운영에서는 KMS 키 사용)
    return hashlib.sha256(("local-dek:" + settings.secret_key).encode()).digest()


def encrypt_str(plain: str) -> str:
    nonce = os.urandom(12)
    ct = AESGCM(_key()).encrypt(nonce, plain.encode("utf-8"), None)
    return _PREFIX + base64.b64encode(nonce + ct).decode("ascii")


def decrypt_str(token: str) -> str:
    if not token.startswith(_PREFIX):
        raise ValueError("unknown ciphertext format")
    blob = base64.b64decode(token[len(_PREFIX) :])
    return AESGCM(_key()).decrypt(blob[:12], blob[12:], None).decode("utf-8")


class EncryptedText(TypeDecorator[str]):
    """DB에는 암호문만 저장되고, ORM에서는 평문 str로 다룬다."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect: Dialect) -> str | None:
        return None if value is None else encrypt_str(value)

    def process_result_value(self, value: Any, dialect: Dialect) -> str | None:
        return None if value is None else decrypt_str(value)
