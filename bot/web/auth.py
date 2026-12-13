"""Вход в мини-приложение: проверка initData по документации Telegram и своя короткая сессия."""
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

INIT_DATA_TTL = 3600
SESSION_TTL = 12 * 3600


def _mac(key: bytes, data: str) -> bytes:
    return hmac.new(key, data.encode(), hashlib.sha256).digest()


def user_from_init_data(init_data: str, token: str, now: float | None = None) -> int | None:
    try:
        fields = dict(parse_qsl(init_data, strict_parsing=True, keep_blank_values=True))
        received = fields.pop("hash")
        check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
        expected = _mac(_mac(b"WebAppData", token), check).hex()
        if not hmac.compare_digest(expected.encode(), received.encode()):
            return None
        age = (now or time.time()) - int(fields["auth_date"])
        if not -60 <= age <= INIT_DATA_TTL:
            return None
        return int(json.loads(fields["user"])["id"])
    except (ValueError, KeyError, TypeError):
        return None


def issue(uid: int, token: str, now: float | None = None) -> str:
    body = f"{uid}.{int((now or time.time()) + SESSION_TTL)}"
    return f"{body}.{_mac(b'session:' + token.encode(), body).hex()}"


def verify(session: str, token: str, now: float | None = None) -> int | None:
    try:
        uid, expires, sign = session.split(".")
        expected = _mac(b"session:" + token.encode(), f"{uid}.{expires}").hex()
        if not hmac.compare_digest(expected.encode(), sign.encode()) or (now or time.time()) > int(expires):
            return None
        return int(uid)
    except ValueError:
        return None
