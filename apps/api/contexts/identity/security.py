import base64
import hashlib
import hmac
import secrets
import struct
import time
import uuid
from collections.abc import Iterable
from typing import Protocol

from cryptography.fernet import Fernet
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import CommonPasswordValidator, MinimumLengthValidator

from contexts.identity.exceptions import PasswordRejectedError


def normalize_email(email: str) -> str:
    local, separator, domain = email.strip().partition("@")
    if not separator or not local or not domain:
        raise ValueError("Invalid email")
    return f"{local.casefold()}@{domain.casefold()}"


def keyed_digest(value: str) -> str:
    return hmac.new(settings.AUTH_TOKEN_KEY.encode(), value.encode(), hashlib.sha256).hexdigest()


def create_session_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(32)
    return raw, keyed_digest(raw)


def create_link_token(record_id: uuid.UUID, purpose: str) -> tuple[str, str]:
    message = f"{record_id}.{purpose}"
    signature = hmac.new(
        settings.AUTH_TOKEN_KEY.encode(), message.encode(), hashlib.sha256
    ).digest()
    encoded = base64.urlsafe_b64encode(signature).decode().rstrip("=")
    raw = f"{message}.{encoded}"
    return raw, keyed_digest(raw)


def parse_link_token(raw: str, purpose: str) -> uuid.UUID:
    parts = raw.split(".")
    if len(parts) != 3 or parts[1] != purpose:
        raise ValueError("Invalid token")
    record_id = uuid.UUID(parts[0])
    expected, _ = create_link_token(record_id, purpose)
    if not hmac.compare_digest(expected, raw):
        raise ValueError("Invalid token")
    return record_id


class BreachedPasswordChecker(Protocol):
    def is_breached(self, password: str) -> bool: ...


class DemoBreachedPasswordChecker:
    _known = frozenset({"password", "password123", "Pwned-Password-123!"})

    def is_breached(self, password: str) -> bool:
        return password in self._known


def validate_new_password(password: str, checker: BreachedPasswordChecker | None = None) -> None:
    try:
        MinimumLengthValidator(min_length=12).validate(password)
        CommonPasswordValidator().validate(password)
    except Exception as exc:  # noqa: BLE001 - validators expose multiple exception types.
        raise PasswordRejectedError from exc
    active_checker = checker or DemoBreachedPasswordChecker()
    if active_checker.is_breached(password):
        raise PasswordRejectedError


def hash_password(password: str) -> str:
    return make_password(password, hasher="argon2")


def verify_password(password: str, encoded: str) -> bool:
    return check_password(password, encoded)


def _fernet() -> Fernet:
    key = hashlib.sha256(settings.AUTH_FIELD_KEY.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt_secret(secret: str) -> str:
    return _fernet().encrypt(secret.encode()).decode()


def decrypt_secret(ciphertext: str) -> str:
    return _fernet().decrypt(ciphertext.encode()).decode()


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def totp_code(secret: str, *, timestamp: int | None = None) -> str:
    current = int(time.time()) if timestamp is None else timestamp
    counter = current // 30
    padded = secret + "=" * (-len(secret) % 8)
    key = base64.b32decode(padded, casefold=True)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{binary % 1_000_000:06d}"


def verify_totp(secret: str, code: str, *, timestamp: int | None = None) -> bool:
    current = int(time.time()) if timestamp is None else timestamp
    return any(
        hmac.compare_digest(totp_code(secret, timestamp=current + drift), code)
        for drift in (-30, 0, 30)
    )


def generate_recovery_codes(count: int = 8) -> tuple[list[str], list[str]]:
    raw = [secrets.token_hex(5) for _ in range(count)]
    return raw, [keyed_digest(value) for value in raw]


def consume_recovery_code(code: str, digests: Iterable[str]) -> tuple[bool, list[str]]:
    values = list(digests)
    candidate = keyed_digest(code)
    remaining = [value for value in values if not hmac.compare_digest(value, candidate)]
    return len(remaining) != len(values), remaining
