"""POST /anh/bao-hong: server tải thử lại rồi mới xoá."""
import pytest

from app.models.anh_mon_an import AnhMonAn
from app.models.danh_muc_mon_an import DanhMucMonAn
from app.models.mon_an import MonAn
from app.repositories import anh_repo
from app.services import anh_service, kiem_tra_anh_service as ka

HONG_URL = "https://anh.vn/hong.jpg"
TOT_URL = "https://anh.vn/tot.jpg"


class _KhongDong:
    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self.db

    def __exit__(self, *_):
        return False


@pytest.fixture()
def mon(db_session, monkeypatch):
    monkeypatch.setattr(anh_service, "SessionLocal", lambda: _KhongDong(db_session))
    dm = DanhMucMonAn(tenDanhMuc="Bún")
    db_session.add(dm)
    db_session.flush()
    mon = MonAn(idDanhMucMonAn=dm.idDanhMucMonAn, tenMon="Bún bò", tenChuanHoa="bun bo", hinhAnh=HONG_URL, trangThai="active")
    db_session.add(mon)
    db_session.flush()
    anh_repo.them_mon(db_session, mon.idMonAn, {"url": HONG_URL})
    anh_repo.them_mon(db_session, mon.idMonAn, {"url": TOT_URL})
    db_session.commit()
    return mon


def _bao(client, monkeypatch, ket_qua, url=HONG_URL):
    da_tai = []

    def kiem_tra(u, **kw):
        da_tai.append((u, kw))
        return ket_qua

    monkeypatch.setattr(ka, "kiem_tra", kiem_tra)
    assert client.post("/api/v1/anh/bao-hong", json={"url": url}).status_code == 202
    return da_tai


def test_anh_hong_that_bi_xoa_va_thay_anh_bia(client, db_session, mon, monkeypatch):
    da_tai = _bao(client, monkeypatch, ka.HONG)
    assert da_tai == [(HONG_URL, {"timeout": 180.0, "khi_qua_han": ka.HONG})]
    assert [a.url for a in db_session.query(AnhMonAn)] == [TOT_URL]
    assert mon.hinhAnh == TOT_URL


@pytest.mark.parametrize("ket_qua", [ka.OK, ka.TAM_THOI])
def test_chua_chac_hong_thi_giu(client, db_session, mon, monkeypatch, ket_qua):
    _bao(client, monkeypatch, ket_qua)
    assert db_session.query(AnhMonAn).count() == 2
    assert mon.hinhAnh == HONG_URL


@pytest.mark.parametrize("url", ["https://la.vn/x.jpg", "http://192.168.1.2:8000/uploads/a.jpg"])
def test_url_la_hoac_http_khong_bi_tai(client, mon, monkeypatch, url):
    assert _bao(client, monkeypatch, ka.HONG, url) == []
