"""Xác thực Google ID token qua endpoint tokeninfo của Google (httpx, không cần thư viện google-auth)."""
from typing import Any

import httpx

from app.core.config import settings
from app.core.exceptions import ExternalServiceError, UnauthorizedError

_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}


def _client_ids() -> set[str]:
    ids = {x.strip() for x in settings.GOOGLE_CLIENT_ID.split(",") if x.strip()}
    if not ids:
        raise ExternalServiceError("Chưa cấu hình GOOGLE_CLIENT_ID", "GOOGLE_NOT_CONFIGURED")
    return ids


def xac_thuc_id_token(id_token: str) -> dict[str, Any]:
    """Trả {email, name, picture}; ném UnauthorizedError nếu token không hợp lệ."""
    ids = _client_ids()
    invalid = UnauthorizedError("Google token không hợp lệ", "INVALID_GOOGLE_TOKEN")
    try:
        r = httpx.get(
            _TOKENINFO_URL, params={"id_token": id_token}, timeout=settings.HTTP_TIMEOUT_GIAY
        )
    except httpx.HTTPError as e:
        raise ExternalServiceError(f"Google lỗi: {e}") from e
    if r.status_code != 200:
        raise invalid
    d = r.json()
    if (
        d.get("aud") not in ids
        or d.get("iss") not in _ISSUERS
        or str(d.get("email_verified")).lower() != "true"
        or not d.get("email")
    ):
        raise invalid
    return {"email": d["email"], "name": d.get("name"), "picture": d.get("picture")}
