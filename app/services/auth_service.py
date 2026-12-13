import hmac
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core import security
from app.core.config import settings
from app.core.constants import OTP_GUI_LAI_SAU_GIAY, OTP_SO_LAN_SAI_TOI_DA, TrangThaiNguoiDung, VaiTro
from app.core.exceptions import AppException, ConflictError, ForbiddenError, UnauthorizedError
from app.models.nguoi_dung import NguoiDung
from app.models.token_dat_lai_mat_khau import TokenDatLaiMatKhau
from app.repositories import nguoi_dung_repo, token_repo
from app.schemas.auth import TokenOut
from app.services import email_service, google_service


def _build_tokens(user: NguoiDung) -> TokenOut:
    return TokenOut(
        accessToken=security.create_access_token(user.idNguoiDung),
        refreshToken=security.create_refresh_token(user.idNguoiDung),
        nguoiDung=user,  # type: ignore[arg-type]  # pydantic from_attributes
    )


def register(db: Session, *, email: str, mat_khau: str, ho_ten: str) -> TokenOut:
    email = email.lower()
    if nguoi_dung_repo.get_by_email(db, email):
        raise ConflictError("Email đã được sử dụng", "EMAIL_EXISTS")
    user = nguoi_dung_repo.create(
        db,
        email=email,
        matKhauMaHoa=security.hash_password(mat_khau),
        hoTen=ho_ten.strip(),
        vaiTro=VaiTro.USER.value,
        trangThai=TrangThaiNguoiDung.ACTIVE.value,
    )
    db.commit()
    return _build_tokens(user)


def login(db: Session, *, email: str, mat_khau: str, require_admin: bool = False) -> TokenOut:
    user = nguoi_dung_repo.get_by_email(db, email)
    if not user or not security.verify_password(mat_khau, user.matKhauMaHoa):
        raise UnauthorizedError("Email hoặc mật khẩu không đúng", "INVALID_CREDENTIALS")
    if user.trangThai != TrangThaiNguoiDung.ACTIVE.value:
        raise ForbiddenError("Tài khoản đã bị khóa", "ACCOUNT_BLOCKED")
    if require_admin and user.vaiTro != VaiTro.ADMIN.value:
        raise ForbiddenError("Tài khoản không có quyền quản trị", "NOT_ADMIN")
    return _build_tokens(user)


def login_google(db: Session, *, id_token: str) -> TokenOut:
    """Đăng nhập Google: định danh theo email đã xác minh; chưa có thì tạo user (không đổi schema DB)."""
    info = google_service.xac_thuc_id_token(id_token)
    email = info["email"].lower()
    user = nguoi_dung_repo.get_by_email(db, email)
    if user:
        if user.trangThai != TrangThaiNguoiDung.ACTIVE.value:
            raise ForbiddenError("Tài khoản đã bị khóa", "ACCOUNT_BLOCKED")
        if not user.anhDaiDien and info.get("picture"):
            user.anhDaiDien = info["picture"]
    else:
        user = nguoi_dung_repo.create(
            db,
            email=email,
            # Cột NOT NULL: mật khẩu ngẫu nhiên không ai biết (muốn dùng mật khẩu thì "quên mật khẩu")
            matKhauMaHoa=security.hash_password(secrets.token_urlsafe(32)),
            hoTen=(info.get("name") or email.split("@")[0]).strip()[:150],
            anhDaiDien=info.get("picture") or None,
            vaiTro=VaiTro.USER.value,
            trangThai=TrangThaiNguoiDung.ACTIVE.value,
        )
    db.commit()
    return _build_tokens(user)


def refresh(db: Session, *, refresh_token: str) -> TokenOut:
    user_id = security.decode_token(refresh_token, security.REFRESH)
    user = nguoi_dung_repo.get_by_id(db, user_id)
    if not user or user.trangThai != TrangThaiNguoiDung.ACTIVE.value:
        raise UnauthorizedError("Tài khoản không hợp lệ", "INVALID_TOKEN")
    return _build_tokens(user)


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt  # MySQL/SQLite trả datetime naive


def forgot_password(db: Session, *, email: str) -> None:
    """Gửi mã OTP 6 số qua email. Luôn thành công với caller để không lộ email nào tồn tại."""
    user = nguoi_dung_repo.get_by_email(db, email)
    if not user or user.trangThai != TrangThaiNguoiDung.ACTIVE.value:
        return
    now = datetime.now(timezone.utc)
    het_han = timedelta(minutes=settings.RESET_TOKEN_EXPIRE_MINUTES)
    cu = token_repo.get_of_user(db, user.idNguoiDung)
    # ngayTao theo giờ của máy chủ DB, nên thời điểm gửi được tính từ hetHanLuc (code đặt theo UTC).
    if cu and not cu.daSuDung and _utc(cu.hetHanLuc) - het_han + timedelta(seconds=OTP_GUI_LAI_SAU_GIAY) > now:
        return
    token_repo.delete_all_for_user(db, user.idNguoiDung)
    raw, hashed = security.generate_reset_otp(user.idNguoiDung)
    token_repo.create(db, user.idNguoiDung, hashed, now + het_han)
    # Gửi trước khi commit: gửi lỗi thì không lưu mã, người dùng gửi lại được ngay.
    email_service.send_reset_password_email(user.email, raw)
    db.commit()


def _kiem_tra_otp(db: Session, email: str, otp: str) -> tuple[NguoiDung, TokenDatLaiMatKhau]:
    """Mã sai thì tăng soLanSai; sai đủ OTP_SO_LAN_SAI_TOI_DA lần thì hủy mã. Email lạ trả lỗi như mã sai."""
    sai = AppException("INVALID_RESET_TOKEN", "Mã xác nhận không đúng hoặc đã hết hạn", 400)
    user = nguoi_dung_repo.get_by_email(db, email)
    if not user or user.trangThai != TrangThaiNguoiDung.ACTIVE.value:
        raise sai
    record = token_repo.get_of_user(db, user.idNguoiDung)
    if not record or record.daSuDung or _utc(record.hetHanLuc) < datetime.now(timezone.utc):
        raise sai
    if not hmac.compare_digest(record.maToken, security.hash_reset_otp(user.idNguoiDung, otp)):
        record.soLanSai += 1
        het_luot = record.soLanSai >= OTP_SO_LAN_SAI_TOI_DA
        if het_luot:
            record.daSuDung = True
        db.commit()
        if het_luot:
            raise AppException("OTP_HET_LUOT", "Bạn đã nhập sai quá nhiều lần, hãy gửi lại mã mới", 400)
        raise sai
    return user, record


def verify_reset_otp(db: Session, *, email: str, otp: str) -> None:
    """Cho app báo mã sai ngay ở bước nhập mã; không đánh dấu mã đã dùng."""
    _kiem_tra_otp(db, email, otp)


def reset_password(db: Session, *, email: str, otp: str, mat_khau_moi: str) -> None:
    user, record = _kiem_tra_otp(db, email, otp)
    user.matKhauMaHoa = security.hash_password(mat_khau_moi)
    record.daSuDung = True
    db.commit()
