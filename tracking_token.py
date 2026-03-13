import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any

DEFAULT_TTL_HOURS = 24 * 30
DEFAULT_TRACKING_SECRET = "change-this-secret-before-production"


class TokenError(ValueError):
    pass


def _b64url_encode(payload: bytes) -> str:
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def _b64url_decode(payload: str) -> bytes:
    padding = "=" * (-len(payload) % 4)
    return base64.urlsafe_b64decode(payload + padding)


def resolve_secret(secret: str | None = None) -> str:
    return (secret or os.getenv("TRACKING_SECRET") or DEFAULT_TRACKING_SECRET).strip()


def create_tracking_token(
    *,
    user_id: str,
    video_url: str,
    ttl_hours: int = DEFAULT_TTL_HOURS,
    secret: str | None = None,
) -> str:
    if ttl_hours <= 0:
        raise ValueError("ttl_hours debe ser mayor a 0")
    if not user_id.strip():
        raise ValueError("user_id es obligatorio")
    if not video_url.strip():
        raise ValueError("video_url es obligatorio")

    payload = {
        "u": user_id.strip(),
        "v": video_url.strip(),
        "exp": int(time.time()) + (ttl_hours * 3600),
    }
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    signature = hmac.new(
        resolve_secret(secret).encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    return f"{payload_b64}.{signature}"


def verify_tracking_token(token: str, secret: str | None = None) -> dict[str, Any]:
    try:
        payload_b64, signature = token.split(".", 1)
    except ValueError as exc:
        raise TokenError("Formato de token invalido") from exc

    expected = hmac.new(
        resolve_secret(secret).encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(signature, expected):
        raise TokenError("Firma del token invalida")

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise TokenError("Payload del token invalido") from exc

    if int(payload.get("exp", 0)) < int(time.time()):
        raise TokenError("Token expirado")
    if not payload.get("u") or not payload.get("v"):
        raise TokenError("Token incompleto")
    return payload
