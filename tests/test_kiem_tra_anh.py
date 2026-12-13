"""Phân loại URL ảnh, httpx giả (monkeypatch), không gọi mạng thật."""
import httpx
import pytest

from app.services import kiem_tra_anh_service as ka

# conftest thay ka.kiem_tra bằng bản giả cho từng test; giữ lại hàm thật từ lúc import
kiem_tra_that = ka.kiem_tra

URL = "https://anh.vn/a.jpg"


class _PhanHoi:
    def __init__(self, status, noi_dung=b""):
        self.status_code = status
        self.noi_dung = noi_dung

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def iter_raw(self):
        yield self.noi_dung


def _gia_lap(monkeypatch, status=200, noi_dung=b"", loi=None):
    da_goi = {}

    def stream(method, url, **kw):
        da_goi.update(kw, url=url)
        if loi:
            raise loi
        return _PhanHoi(status, noi_dung)

    monkeypatch.setattr(ka.httpx, "stream", stream)
    return da_goi


@pytest.mark.parametrize(
    "noi_dung",
    [
        b"\xff\xd8\xff\xe0" + b"0" * 40,
        b"\x89PNG\r\n\x1a\n" + b"0" * 40,
        b"GIF89a" + b"0" * 40,
        b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"0" * 40,
    ],
)
def test_dinh_dang_app_doc_duoc(monkeypatch, noi_dung):
    _gia_lap(monkeypatch, noi_dung=noi_dung)
    assert kiem_tra_that(URL) == ka.OK


def test_gui_user_agent_cua_app(monkeypatch):
    da_goi = _gia_lap(monkeypatch, noi_dung=b"\xff\xd8\xff")
    kiem_tra_that(URL)
    assert da_goi["headers"]["User-Agent"].startswith("okhttp/")
    assert da_goi["follow_redirects"] is True


@pytest.mark.parametrize(
    "noi_dung", [b"<!DOCTYPE html><html>", b"<svg xmlns=", b"\x00\x00\x00\x1cftypavif", b""]
)
def test_200_nhung_khong_phai_anh_doc_duoc_la_hong(monkeypatch, noi_dung):
    _gia_lap(monkeypatch, noi_dung=noi_dung)
    assert kiem_tra_that(URL) == ka.HONG


@pytest.mark.parametrize("status", [403, 404, 410])
def test_loi_4xx_la_hong(monkeypatch, status):
    _gia_lap(monkeypatch, status=status)
    assert kiem_tra_that(URL) == ka.HONG


def test_http_bi_loai_ma_khong_can_tai(monkeypatch):
    da_goi = _gia_lap(monkeypatch)
    assert kiem_tra_that("http://anh.vn/a.jpg") == ka.HONG
    assert da_goi == {}


def test_url_khong_hop_le_la_hong(monkeypatch):
    _gia_lap(monkeypatch, loi=httpx.InvalidURL("sai"))
    assert kiem_tra_that(URL) == ka.HONG


@pytest.mark.parametrize("status", [429, 500, 503])
def test_loi_may_chu_la_tam_thoi(monkeypatch, status):
    _gia_lap(monkeypatch, status=status)
    assert kiem_tra_that(URL) == ka.TAM_THOI


@pytest.mark.parametrize("loi", [httpx.ReadTimeout("chậm"), httpx.ConnectError("mất mạng")])
def test_loi_mang_la_tam_thoi(monkeypatch, loi):
    _gia_lap(monkeypatch, loi=loi)
    assert kiem_tra_that(URL) == ka.TAM_THOI
