import json

import pytest

from sqlalchemy.orm import sessionmaker

from app.core.constants import LoaiThuThap
from app.core.exceptions import ExternalServiceError
from app.models.mon_an import MonAn
from app.services import dich_mon_an_service, llm_service, thu_thap_service
from tests.conftest import auth_header
from tests.du_lieu_mau import tao_du_lieu


def test_api_hien_thi_va_tim_ten_mon_hai_ngon_ngu(client, db_session, user_token):
    du_lieu = tao_du_lieu(db_session)
    mon = du_lieu["bun_bo"]
    mon.moTa = "Món bún đặc sản Huế."
    mon.tenHienThiEn = "Hue-style beef noodle soup"
    mon.moTaEn = "A noodle soup from Huế."
    db_session.commit()

    headers = {"Accept-Language": "en-US,vi;q=0.8"}
    for q in ["Bún bò Huế", "bun bo hue", "beef noodle soup"]:
        response = client.get("/api/v1/mon-an", params={"q": q}, headers=headers)
        assert "Accept-Language" in response.headers["Vary"]
        assert response.json()["total"] == 1
        mon_out = response.json()["items"][0]
        assert mon_out["tenMon"] == mon.tenMon
        assert mon_out["moTa"] == mon.moTa
        assert mon_out["tenHienThi"] == mon.tenHienThiEn
        assert mon_out["moTaHienThi"] == mon.moTaEn

    url = f"/api/v1/mon-an/{mon.idMonAn}"
    assert client.get(url).json()["tenHienThi"] == mon.tenMon
    assert client.get(url, headers={"Accept-Language": "en;q=0.3, vi;q=0.8"}).json()["moTaHienThi"] == mon.moTa
    assert client.get(url, headers={"Accept-Language": "fr"}).json()["moTaHienThi"] == mon.moTa
    assert client.get(url, headers=headers).json()["moTaHienThi"] == mon.moTaEn

    menu = client.get(f"/api/v1/dia-diem/{du_lieu['gan'].idDiaDiem}", headers=headers).json()["monAn"]
    assert any(item["monAn"]["tenHienThi"] == mon.tenHienThiEn for item in menu)
    assert any(item["monAn"]["tenHienThi"] == "Bánh bèo" for item in menu)

    yc_url = "/api/v1/users/me/yeu-thich"
    auth = auth_header(user_token)
    assert client.post(yc_url, headers=auth, json={"idMonAn": str(mon.idMonAn)}).status_code == 201
    assert client.get(yc_url, headers={**auth, **headers}).json()["monAn"][0]["tenHienThi"] == mon.tenHienThiEn


def test_dich_lai_sau_khi_crawler_cap_nhat_mo_ta(db_session, monkeypatch):
    du_lieu = tao_du_lieu(db_session)
    mon = du_lieu["bun_bo"]
    mon.moTa = "Món bún đặc sản Huế."
    db_session.commit()
    sessions = sessionmaker(bind=db_session.get_bind())
    goi = []

    def dich(prompt, schema, **kwargs):
        assert kwargs["thu_tu"] == "gemini"
        nguon = json.loads(prompt.split("\n", 1)[1])
        goi.extend(item["id"] for item in nguon)
        return [
            {"id": item["id"], "tenHienThiEn": "Hue dish", "moTaEn": "Translated description"}
            for item in reversed(nguon)
        ]

    monkeypatch.setattr(llm_service, "generate_json", dich)
    assert dich_mon_an_service.chay(sessions) == {"da_dich": 3, "chua_dich": 0}
    db_session.refresh(mon)
    assert mon.moTaEn == "Translated description"
    assert dich_mon_an_service.chay(sessions)["da_dich"] == 0
    assert len(goi) == 3
    assert str(du_lieu["bi_an"].idMonAn) not in goi

    thu_thap_service._cap_nhat_mon(
        db_session, mon, {"trangThai": "active", "maWikipedia": None, "moTa": "Mô tả mới."}, mon.idDanhMucMonAn
    )
    db_session.commit()
    assert mon.tenHienThiEn is None
    assert mon.moTaEn is None

    def loi(*args, **kwargs):
        raise ExternalServiceError("Tạm lỗi", "GEMINI_ERROR")

    monkeypatch.setattr(llm_service, "generate_json", loi)
    assert dich_mon_an_service.chay(sessions) == {"da_dich": 0, "chua_dich": 1}
    assert mon.moTa == "Mô tả mới."

    monkeypatch.setattr(llm_service, "generate_json", dich)
    assert dich_mon_an_service.chay(sessions) == {"da_dich": 1, "chua_dich": 0}
    assert goi[-1] == str(mon.idMonAn)


@pytest.mark.parametrize("loai,buoc", [
    (LoaiThuThap.MON_AN, "thu_thap_mon_an"),
    (LoaiThuThap.DIA_DIEM, "thu_thap_dia_diem"),
])
def test_admin_dich_mon_ngay_trong_luot_thu_thap(db_session, monkeypatch, loai, buoc):
    du_lieu = tao_du_lieu(db_session)
    id_mon = du_lieu["bi_an"].idMonAn
    sessions = sessionmaker(bind=db_session.get_bind())

    def thu_thap_gia(db, *_args):
        trang_thai = thu_thap_service.trang_thai(db)
        assert trang_thai.dangChay and trang_thai.lanCuoi.giaiDoan == "thu_thap"
        mon = db.get(MonAn, id_mon)
        mon.trangThai = "active"
        db.commit()
        thu_thap_service._ghi_nhan("monAn", id_mon, loai == LoaiThuThap.MON_AN)
        return {"daXuLy": 1}

    def dich_gia(prompt, _schema, **_kwargs):
        with sessions() as db:
            trang_thai = thu_thap_service.trang_thai(db)
        assert trang_thai.dangChay and trang_thai.lanCuoi.giaiDoan == "dich"
        nguon = json.loads(prompt.split("\n", 1)[1])
        assert [item["id"] for item in nguon] == [str(id_mon)]
        return [{"id": str(id_mon), "tenHienThiEn": "Hue dish", "moTaEn": ""}]

    monkeypatch.setattr(thu_thap_service, buoc, thu_thap_gia)
    monkeypatch.setattr(thu_thap_service, "_lan_cuoi", None)
    monkeypatch.setattr(llm_service, "generate_json", dich_gia)

    kq = thu_thap_service.chay(loai, session_factory=sessions, dich_sau_thu_thap=True)

    with sessions() as db:
        trang_thai = thu_thap_service.trang_thai(db)
        assert not trang_thai.dangChay and trang_thai.lanCuoi.giaiDoan is None
        assert trang_thai.lanCuoi.ketQua == kq
        assert db.get(MonAn, id_mon).tenHienThiEn == "Hue dish"
    assert kq["dichMonAn"] == {"daDich": 1, "chuaDich": 0}


def test_luot_admin_khong_co_mon_can_dich(db_session, monkeypatch):
    sessions = sessionmaker(bind=db_session.get_bind())
    monkeypatch.setattr(thu_thap_service, "thu_thap_dia_diem", lambda *_args: {"quanMoi": 1})
    monkeypatch.setattr(thu_thap_service, "_lan_cuoi", None)

    def khong_duoc_goi(*_args, **_kwargs):
        pytest.fail("Không gọi Gemini khi lượt thu thập không có món nào")

    monkeypatch.setattr(llm_service, "generate_json", khong_duoc_goi)
    kq = thu_thap_service.chay(LoaiThuThap.DIA_DIEM, session_factory=sessions, dich_sau_thu_thap=True)
    assert kq["dichMonAn"] == {"daDich": 0, "chuaDich": 0}


def test_loi_gemini_dem_ca_mon_chua_den_luot(db_session, monkeypatch):
    du_lieu = tao_du_lieu(db_session)
    ids_mon = tuple(du_lieu[key].idMonAn for key in ("bun_bo", "banh_beo", "che_chay"))
    sessions = sessionmaker(bind=db_session.get_bind())
    monkeypatch.setattr(dich_mon_an_service, "_CO_LO", 1)
    da_goi = []

    def dich_gia(prompt, _schema, **_kwargs):
        if da_goi:
            raise ExternalServiceError("Tạm lỗi", "GEMINI_ERROR")
        doi_tuong, = json.loads(prompt.split("\n", 1)[1])
        da_goi.append(doi_tuong["id"])
        return [{"id": doi_tuong["id"], "tenHienThiEn": "Hue dish", "moTaEn": ""}]

    monkeypatch.setattr(llm_service, "generate_json", dich_gia)
    assert dich_mon_an_service.chay(sessions, ids_mon=ids_mon) == {"da_dich": 1, "chua_dich": 2}
