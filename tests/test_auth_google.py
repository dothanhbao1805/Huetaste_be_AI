import httpx
import pytest

from app.core.config import settings
from app.models import NguoiDung
from tests.conftest import auth_header

URL = "/api/v1/auth/google"
CLIENT_ID = "web-client.apps.googleusercontent.com"


class _Resp:
    def __init__(self, status=200, data=None):
        self.status_code = status
        self._data = data or {}

    def json(self):
        return self._data


def _info(**kw):
    d = {
        "aud": CLIENT_ID,
        "iss": "https://accounts.google.com",
        "email": "gg@example.com",
        "email_verified": "true",
        "name": "Nguyen Google",
        "picture": "https://x/p.png",
    }
    d.update(kw)
    return d


@pytest.fixture()
def gia_google(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", CLIENT_ID)
    holder = {"resp": _Resp(200, _info())}
    monkeypatch.setattr(httpx, "get", lambda *a, **k: holder["resp"])
    return holder


def test_tao_user_moi(client, gia_google):
    r = client.post(URL, json={"idToken": "t"})
    assert r.status_code == 200
    body = r.json()
    assert body["nguoiDung"]["email"] == "gg@example.com"
    assert body["nguoiDung"]["hoTen"] == "Nguyen Google"
    me = client.get("/api/v1/users/me", headers=auth_header(body["accessToken"]))
    assert me.status_code == 200


def test_lan_hai_khong_tao_trung(client, gia_google, db_session):
    a = client.post(URL, json={"idToken": "t"}).json()
    b = client.post(URL, json={"idToken": "t"}).json()
    assert a["nguoiDung"]["idNguoiDung"] == b["nguoiDung"]["idNguoiDung"]
    assert db_session.query(NguoiDung).count() == 1


def test_lien_ket_tai_khoan_email_cu(client, gia_google):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "gg@example.com", "matKhau": "matkhau123", "hoTen": "Cu"},
    ).json()
    g = client.post(URL, json={"idToken": "t"}).json()
    assert g["nguoiDung"]["idNguoiDung"] == reg["nguoiDung"]["idNguoiDung"]
    ok = client.post("/api/v1/auth/login", json={"email": "gg@example.com", "matKhau": "matkhau123"})
    assert ok.status_code == 200


@pytest.mark.parametrize(
    "resp",
    [
        _Resp(400, {"error": "invalid_token"}),
        _Resp(200, _info(aud="khac")),
        _Resp(200, _info(email_verified="false")),
        _Resp(200, _info(iss="evil.com")),
    ],
)
def test_token_sai(client, gia_google, resp):
    gia_google["resp"] = resp
    r = client.post(URL, json={"idToken": "t"})
    assert r.status_code == 401
    assert r.json()["code"] == "INVALID_GOOGLE_TOKEN"


def test_user_bi_khoa(client, gia_google, db_session):
    client.post(URL, json={"idToken": "t"})
    db_session.query(NguoiDung).update({"trangThai": "blocked"})
    db_session.commit()
    r = client.post(URL, json={"idToken": "t"})
    assert r.status_code == 403
    assert r.json()["code"] == "ACCOUNT_BLOCKED"


def test_chua_cau_hinh(client, monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "")
    r = client.post(URL, json={"idToken": "t"})
    assert r.json()["code"] == "GOOGLE_NOT_CONFIGURED"


def test_loi_mang(client, gia_google, monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectError("x")

    monkeypatch.setattr(httpx, "get", boom)
    r = client.post(URL, json={"idToken": "t"})
    assert r.status_code == 502
