from datetime import date, datetime, time

import pytest
from sqlalchemy import select

from app.models import LichSuScan, NguoiDung, NhuCauTheoNgay, ThongBao
from app.services import thong_bao_service as tb
from app.services import thoi_tiet_service, thu_thap_service
from app.services.ngu_canh_service import TZ_VN
from tests.conftest import auth_header
from tests.du_lieu_mau import tao_du_lieu
from tests.test_admin import _admin_token
from tests.test_bao_cao import URL_ADMIN, _gui

URL = "/api/v1/users/me/thong-bao"
NGAY = date(2026, 11, 28)


@pytest.fixture(autouse=True)
def khong_co_thoi_tiet(monkeypatch):
    """Endpoint dùng giờ thật: mặc định không có thời tiết để test không gọi mạng."""
    monkeypatch.setattr(thoi_tiet_service, "lay_thoi_tiet", lambda *_: None)


@pytest.fixture()
def khong_phai_ram(monkeypatch):
    monkeypatch.setattr(tb, "la_ngay_ram", lambda d: False)


def _user(db_session) -> NguoiDung:
    return db_session.scalar(select(NguoiDung).where(NguoiDung.email == "user@test.com"))


def _luc(gio: int, phut: int = 0) -> datetime:
    return datetime.combine(NGAY, time(gio, phut), tzinfo=TZ_VN)


def _theo_loai(db_session, loai: str) -> list[ThongBao]:
    return list(db_session.scalars(select(ThongBao).where(ThongBao.loai == loai)))


def test_bao_cao_da_xu_ly(client, db_session, user_token, admin_user):
    d = tao_du_lieu(db_session)
    bc = _gui(client, auth_header(user_token), d).json()
    body = {
        "chiTiet": [{"idChiTietBaoCao": bc["chiTiet"][0]["idChiTietBaoCao"], "ketQua": "VI_PHAM"}],
        "ketQuaXuLy": "Cảm ơn bạn",
    }
    assert client.post(f"{URL_ADMIN}/{bc['idBaoCao']}/xu-ly", json=body, headers=auth_header(_admin_token(client))).status_code == 200

    r = client.get(URL, headers=auth_header(user_token)).json()
    [item] = [i for i in r["items"] if i["loai"] == "BAO_CAO"]
    assert item["idBaoCao"] == bc["idBaoCao"] and not item["daDoc"]
    assert "Đã gỡ 1 món" in item["noiDung"] and "Cảm ơn bạn" in item["noiDung"]


def test_mon_scan_duoc_bo_sung(client, db_session, user_token):
    d = tao_du_lieu(db_session)
    user = _user(db_session)
    mon = d["bun_bo"]
    db_session.add_all([
        LichSuScan(idNguoiDung=user.idNguoiDung, idMonAn=mon.idMonAn, duongDanAnh="/uploads/a.jpg"),
        LichSuScan(idNguoiDung=user.idNguoiDung, idMonAn=mon.idMonAn, duongDanAnh="/uploads/b.jpg"),
        LichSuScan(idNguoiDung=user.idNguoiDung, idMonAn=mon.idMonAn, duongDanAnh="/uploads/c.jpg", daXoa=True),
    ])
    db_session.flush()
    thu_thap_service._bao_mon_scan(db_session, mon)
    thu_thap_service._bao_mon_scan(db_session, mon)  # làm giàu lại không báo thêm
    db_session.commit()
    [item] = _theo_loai(db_session, "MON_SCAN")
    assert item.idMonAn == mon.idMonAn and mon.tenMon in item.tieuDe


def test_ngay_ram(db_session, user_token, monkeypatch):
    user = _user(db_session)
    monkeypatch.setattr(tb, "la_ngay_ram", lambda d: True)
    monkeypatch.setattr(tb, "duong_sang_am", lambda d: (15, 10, 2026, False))
    tb.tao_den_han(db_session, user, _luc(5, 59))
    assert not _theo_loai(db_session, "NGAY_RAM")  # quá sớm
    tb.tao_den_han(db_session, user, _luc(6))
    tb.tao_den_han(db_session, user, _luc(9))
    [item] = _theo_loai(db_session, "NGAY_RAM")
    assert item.tieuDe == "Hôm nay là ngày rằm"


def test_thoi_tiet_moi_ngay_mot_lan(db_session, user_token, monkeypatch, khong_phai_ram):
    tao_du_lieu(db_session)
    user = _user(db_session)
    monkeypatch.setattr(thoi_tiet_service, "lay_thoi_tiet", lambda *_: {"nhietDo": 20.4, "thoiTiet": "lanh"})
    tb.tao_den_han(db_session, user, _luc(6, 59))
    assert not _theo_loai(db_session, "THOI_TIET")
    tb.tao_den_han(db_session, user, _luc(7))
    tb.tao_den_han(db_session, user, _luc(18))
    [item] = _theo_loai(db_session, "THOI_TIET")
    assert item.noiDung.startswith("Trời se lạnh, 20°C. Thử ") and item.idMonAn is not None


def test_thoi_tiet_loi_thi_thu_lai_sau(db_session, user_token, monkeypatch, khong_phai_ram):
    tao_du_lieu(db_session)
    user = _user(db_session)
    tb.tao_den_han(db_session, user, _luc(8))  # fixture: không lấy được thời tiết
    assert not _theo_loai(db_session, "THOI_TIET")
    monkeypatch.setattr(thoi_tiet_service, "lay_thoi_tiet", lambda *_: {"nhietDo": 33.0, "thoiTiet": "nong"})
    tb.tao_den_han(db_session, user, _luc(9))
    assert len(_theo_loai(db_session, "THOI_TIET")) == 1


def test_nhac_bua_an_truoc_30_phut(db_session, user_token, khong_phai_ram):
    user = _user(db_session)
    db_session.add(
        NhuCauTheoNgay(idNguoiDung=user.idNguoiDung, ngay=NGAY, buaAn="trua", gioAn=time(12, 0), nganSach=50000)
    )
    db_session.add(NhuCauTheoNgay(idNguoiDung=user.idNguoiDung, ngay=NGAY, buaAn="toi"))  # không đặt giờ
    db_session.commit()
    for gio, phut in ((11, 29), (12, 0)):
        tb.tao_den_han(db_session, user, _luc(gio, phut))
    assert not _theo_loai(db_session, "NHAC_BUA_AN")
    tb.tao_den_han(db_session, user, _luc(11, 30))
    tb.tao_den_han(db_session, user, _luc(11, 50))
    [item] = _theo_loai(db_session, "NHAC_BUA_AN")
    assert item.tieuDe == "Sắp đến bữa trưa" and "12:00" in item.noiDung and "50.000đ" in item.noiDung


def test_doc_thong_bao(client, db_session, user_token):
    user = _user(db_session)
    for i in range(3):
        tb.tao(db_session, user.idNguoiDung, tb.LoaiThongBao.NGAY_RAM, f"k{i}", f"Tiêu đề {i}", "Nội dung")
    db_session.commit()
    h = auth_header(user_token)
    assert client.get(f"{URL}/chua-doc", headers=h).json() == {"soChuaDoc": 3}

    trang = client.get(URL, params={"size": 2}, headers=h).json()
    assert trang["total"] == 3 and len(trang["items"]) == 2
    id_dau = trang["items"][0]["idThongBao"]
    assert client.post(f"{URL}/{id_dau}/da-doc", headers=h).status_code == 200
    assert client.get(f"{URL}/chua-doc", headers=h).json() == {"soChuaDoc": 2}

    # người khác không đọc được thông báo của mình
    khac = client.post("/api/v1/auth/register", json={"email": "b@test.com", "matKhau": "password123", "hoTen": "B"})
    hb = auth_header(khac.json()["accessToken"])
    r = client.post(f"{URL}/{id_dau}/da-doc", headers=hb)
    assert r.status_code == 404 and r.json()["code"] == "THONG_BAO_NOT_FOUND"
    assert client.get(URL, headers=hb).json()["total"] == 0

    assert client.post(f"{URL}/da-doc-tat-ca", headers=h).status_code == 200
    assert client.get(f"{URL}/chua-doc", headers=h).json() == {"soChuaDoc": 0}
    assert client.get(URL, headers={}).status_code == 401
