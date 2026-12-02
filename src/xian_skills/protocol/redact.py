"""Redact credential-like fields before logs leave the capture directory."""

from __future__ import annotations

import re

_EXACT = {
    "password",
    "passwd",
    "pwd",
    "token",
    "access_token",
    "refresh_token",
    "session",
    "session_key",
    "secret",
    "cookie",
    "authorization",
    "auth",
    "auth_ticket",
    "login_ticket",
    "session_ticket",
    "sso_ticket",
}
_PARTS = ("password", "passwd", "token", "secret", "cookie", "session_key", "auth_ticket", "login_ticket")
_RE_PLAYER_RID = re.compile(r"^(?:U[0-9A-Fa-f]{6,}|[A-Za-z0-9_]+_(?:player_pk|oppo)\d*)$")


def sensitive_key(key: object) -> bool:
    text = str(key).strip().lower()
    if text in _EXACT:
        return True
    return any(part in text for part in _PARTS)


def redact(obj):
    if isinstance(obj, dict):
        cleaned = {}
        for key, value in obj.items():
            if sensitive_key(key):
                cleaned[key] = "[redacted]"
            elif key == "_body_hex":
                cleaned[key] = "[ciphertext-omitted]"
            else:
                cleaned[key] = redact(value)
        return cleaned
    if isinstance(obj, list):
        return [redact(item) for item in obj]
    return obj


def mask_rid(text: str | None) -> str | None:
    if text is None or not isinstance(text, str):
        return text
    if _RE_PLAYER_RID.match(text):
        return text[:2] + "…" + text[-2:]
    if len(text) < 8:
        return text
    return text[:2] + "…" + text[-2:]


def mask_player_rid(text: str | None) -> str | None:
    """Strictly replace player / PVP-mirror RIDs with `<REDACTED_RID#hash4>` while keeping short monster slot tags."""
    if text is None or not isinstance(text, str):
        return text
    if _RE_PLAYER_RID.match(text) or len(text) >= 8:
        import hashlib

        h4 = hashlib.sha256(text.encode("utf-8")).hexdigest()[:4]
        return f"<REDACTED_RID#{h4}>"
    return text
