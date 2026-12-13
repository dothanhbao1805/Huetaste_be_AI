from datetime import timedelta

from sqlalchemy import func, select

from app.core.config import settings
from app.core.constants import OTP_GUI_LAI_SAU_GIAY, OTP_SO_LAN_SAI_TOI_DA
from app.models.token_dat_lai_mat_khau import TokenDatLaiMatKhau
from app.services import email_service
from tests.conftest import auth_header


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_register_login_me(client):
    body = {"email": "A@Test.com", "matKhau": "password123", "hoTen": "A"}
    r = client.post("/api/v1/auth/register", json=body)
    assert r.status_code == 201
    assert r.json()["nguoiDung"]["email"] == "a@test.com"

    assert client.post("/api/v1/auth/register", json=body).status_code == 409

    r = client.post("/api/v1/auth/login", json={"email": "a@test.com", "matKhau": "password123"})
    assert r.status_code == 200
    token = r.json()["accessToken"]

    me = client.get("/api/v1/users/me", headers=auth_header(token))
    assert me.status_code == 200 and me.json()["hoTen"] == "A"


def test_login_wrong_password(client, user_token):
    r = client.post("/api/v1/auth/login", json={"email": "user@test.com", "matKhau": "wrongpass1"})
    assert r.status_code == 401
    assert r.json()["code"] == "INVALID_CREDENTIALS"


def test_me_requires_auth(client):
    assert client.get("/api/v1/users/me").status_code == 401


def test_refresh(client):
    r = client.post(
        "/api/v1/auth/register",
        json={"email": "r@test.com", "matKhau": "password123", "hoTen": "R"},
    )
    refresh = r.json()["refreshToken"]
    assert client.post("/api/v1/auth/refresh", json={"refreshToken": refresh}).status_code == 200
    # access token không dùng được làm refresh
    access = r.json()["accessToken"]
    assert client.post("/api/v1/auth/refresh", json={"refreshToken": access}).status_code == 401


def test_update_profile_and_change_password(client, user_token):
    h = auth_header(user_token)
    r = client.patch("/api/v1/users/me", json={"hoTen": "Ten Moi"}, headers=h)
    assert r.status_code == 200 and r.json()["hoTen"] == "Ten Moi"

    bad = client.post(
        "/api/v1/users/me/change-password",
        json={"matKhauCu": "sai", "matKhauMoi": "newpassword1"},
        headers=h,
    )
    assert bad.status_code == 400
    ok = client.post(
        "/api/v1/users/me/change-password",
        json={"matKhauCu": "password123", "matKhauMoi": "newpassword1"},
        headers=h,
    )
    assert ok.status_code == 200
    r = client.post("/api/v1/auth/login", json={"email": "user@test.com", "matKhau": "newpassword1"})
    assert r.status_code == 200


def _gui_ma(client, monkeypatch, email: str = "user@test.com") -> dict:
    sent: dict = {}
    monkeypatch.setattr(email_service, "send_reset_password_email", lambda to, otp: sent.update(to=to, otp=otp))
    assert client.post("/api/v1/auth/forgot-password", json={"email": email}).status_code == 200
    return sent


def _ma_khac(otp: str) -> str:
    return f"{(int(otp) + 1) % 1_000_000:06d}"


def _lui_lan_gui(db_session, **delta) -> None:
    """Làm như mã hiện tại đã được gửi sớm hơn `delta`."""
    record = db_session.scalar(select(TokenDatLaiMatKhau))
    record.hetHanLuc -= timedelta(**delta)
    db_session.commit()


def _verify(client, otp: str, email: str = "user@test.com"):
    return client.post("/api/v1/auth/verify-otp", json={"email": email, "otp": otp})


def _reset(client, otp: str, mat_khau: str = "resetpass123"):
    return client.post(
        "/api/v1/auth/reset-password", json={"email": "user@test.com", "otp": otp, "matKhauMoi": mat_khau}
    )


def test_forgot_and_reset_password(client, user_token, monkeypatch):
    sent = _gui_ma(client, monkeypatch)
    otp = sent["otp"]
    assert sent["to"] == "user@test.com" and len(otp) == 6 and otp.isdigit()

    # email không tồn tại vẫn trả 200, không gửi mail
    assert not _gui_ma(client, monkeypatch, "no@test.com")

    r = _verify(client, _ma_khac(otp))
    assert r.status_code == 400 and r.json()["code"] == "INVALID_RESET_TOKEN"
    assert _verify(client, otp).status_code == 200
    assert _verify(client, otp, email="no@test.com").json()["code"] == "INVALID_RESET_TOKEN"
    assert _verify(client, "12ab56").status_code == 422

    assert _reset(client, otp).status_code == 200
    # mã chỉ dùng được một lần
    r = _reset(client, otp, "another12345")
    assert r.status_code == 400 and r.json()["code"] == "INVALID_RESET_TOKEN"
    r = client.post("/api/v1/auth/login", json={"email": "user@test.com", "matKhau": "resetpass123"})
    assert r.status_code == 200


def test_otp_sai_qua_nhieu_lan(client, user_token, monkeypatch):
    otp = _gui_ma(client, monkeypatch)["otp"]
    for _ in range(OTP_SO_LAN_SAI_TOI_DA - 1):
        assert _verify(client, _ma_khac(otp)).json()["code"] == "INVALID_RESET_TOKEN"
    r = _verify(client, _ma_khac(otp))
    assert r.status_code == 400 and r.json()["code"] == "OTP_HET_LUOT"
    # mã đã bị hủy, nhập đúng cũng không được
    assert _reset(client, otp).json()["code"] == "INVALID_RESET_TOKEN"
    # mã bị hủy thì gửi mã mới được ngay
    assert _gui_ma(client, monkeypatch)


def test_gui_lai_ma_sau_60_giay(client, db_session, user_token, monkeypatch):
    _gui_ma(client, monkeypatch)
    assert not _gui_ma(client, monkeypatch)  # gửi lại quá sớm thì bỏ qua

    _lui_lan_gui(db_session, seconds=OTP_GUI_LAI_SAU_GIAY + 1)
    otp = _gui_ma(client, monkeypatch)["otp"]
    assert db_session.scalar(select(func.count()).select_from(TokenDatLaiMatKhau)) == 1  # mã cũ đã bị xóa
    assert _verify(client, otp).status_code == 200


def test_otp_het_han(client, db_session, user_token, monkeypatch):
    otp = _gui_ma(client, monkeypatch)["otp"]
    _lui_lan_gui(db_session, minutes=settings.RESET_TOKEN_EXPIRE_MINUTES, seconds=1)
    assert _verify(client, otp).json()["code"] == "INVALID_RESET_TOKEN"
