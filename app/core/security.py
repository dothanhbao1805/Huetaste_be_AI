import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import settings
from app.core.exceptions import UnauthorizedError

ACCESS = "access"
REFRESH = "refresh"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def _create_token(subject: uuid.UUID, token_type: str, expires: timedelta) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(subject), "type": token_type, "iat": now, "exp": now + expires}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_access_token(user_id: uuid.UUID) -> str:
    return _create_token(user_id, ACCESS, timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))


def create_refresh_token(user_id: uuid.UUID) -> str:
    return _create_token(user_id, REFRESH, timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS))


def decode_token(token: str, expected_type: str) -> uuid.UUID:
    """Trả về user id; ném UnauthorizedError nếu token sai/hết hạn/sai loại."""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        if payload.get("type") != expected_type:
            raise UnauthorizedError("Loại token không hợp lệ", "INVALID_TOKEN")
        return uuid.UUID(payload["sub"])
    except jwt.ExpiredSignatureError:
        raise UnauthorizedError("Token đã hết hạn", "TOKEN_EXPIRED")
    except (jwt.PyJWTError, KeyError, ValueError):
        raise UnauthorizedError("Token không hợp lệ", "INVALID_TOKEN")


OTP_SO_CHU_SO = 6


def generate_reset_otp(user_id: uuid.UUID) -> tuple[str, str]:
    """Trả về (mã OTP 6 số gửi qua email, hash SHA-256 để lưu vào DB)."""
    raw = f"{secrets.randbelow(10**OTP_SO_CHU_SO):0{OTP_SO_CHU_SO}d}"
    return raw, hash_reset_otp(user_id, raw)


def hash_reset_otp(user_id: uuid.UUID, otp: str) -> str:
    # Gắn id người dùng: hai người trùng mã vẫn ra hash khác nhau, không phạm uq_token_matoken.
    return hashlib.sha256(f"{user_id}:{otp}".encode("utf-8")).hexdigest()
