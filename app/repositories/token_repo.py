import uuid
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.token_dat_lai_mat_khau import TokenDatLaiMatKhau


def create(db: Session, user_id: uuid.UUID, hashed_token: str, expires_at: datetime) -> TokenDatLaiMatKhau:
    token = TokenDatLaiMatKhau(idNguoiDung=user_id, maToken=hashed_token, hetHanLuc=expires_at)
    db.add(token)
    db.flush()
    return token


def get_of_user(db: Session, user_id: uuid.UUID) -> TokenDatLaiMatKhau | None:
    """Mã hiện tại của người dùng; mỗi người chỉ giữ một mã (gửi mã mới thì mã cũ bị xóa)."""
    return db.scalar(select(TokenDatLaiMatKhau).where(TokenDatLaiMatKhau.idNguoiDung == user_id))


def delete_all_for_user(db: Session, user_id: uuid.UUID) -> None:
    db.execute(delete(TokenDatLaiMatKhau).where(TokenDatLaiMatKhau.idNguoiDung == user_id))
