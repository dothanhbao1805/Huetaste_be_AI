import json as json_lib
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import httpx
import pytest
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.constants import LoaiThuThap
from app.core.han_thu_thap import HetGioThuThap
from app.models import DanhMucMonAn, MonAn
from app.repositories import mon_an_repo, nguyen_lieu_repo
from app.services import dinh_duong_service, gemini_service, worker_service
from scripts import worker

_URL = "https://example.org/cooked-dish"


def _item(dish):
    thanh_phan = [
        {"stt": i, "khoiLuongG": gram, "nangLuongKcal": kcal, "damG": dam, "carbohydrateG": carb, "chatBeoG": beo}
        for i, (gram, kcal, dam, carb, beo) in enumerate([(60, 200, 20, 10, 5), (40, 50, 5, None, 1)], 1)
    ]
    return {"idMonAn": dish["idMonAn"], "donViKhoiLuong": "g", "donViNangLuong": "kcal", "thanhPhan": thanh_phan}


@pytest.fixture
def gemini_gia(monkeypatch):
    state = {"goi": [], "status": 200, "ket_qua": lambda ds: [_item(dish) for dish in ds]}
    monkeypatch.setattr(settings, "SERPER_API_KEY", "")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "key-gia")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "model-gia")
    monkeypatch.setattr(settings, "GEMINI_MODEL_DU_PHONG", "")
    monkeypatch.setattr(gemini_service, "_qua_tai_den", {})

    def post(url, *, json, headers, timeout):
        assert url == "https://generativelanguage.googleapis.com/v1beta/models/model-gia:generateContent"
        assert headers["x-goog-api-key"] == "key-gia"
        prompt = json["contents"][0]["parts"][0]["text"]
        ds = json_lib.loads(prompt.split("\n", 1)[1])
        state["goi"].append(ds)
        if state["status"] != 200:
            return httpx.Response(state["status"], json={"error": "Lỗi mô phỏng"})
        return httpx.Response(200, json={
            "candidates": [{"content": {"parts": [{"text": json_lib.dumps(state["ket_qua"](ds))}]}}],
        })

    monkeypatch.setattr(httpx, "post", post)
    return state


@pytest.fixture
def danh_muc(db_session):
    dm = DanhMucMonAn(tenDanhMuc="Món Huế")
    db_session.add(dm)
    db_session.commit()
    return dm.idDanhMucMonAn


def _gan_nguyen_lieu(db, mon, ten_phu):
    chinh = nguyen_lieu_repo.get_or_create(db, "Thịt bò")
    phu = nguyen_lieu_repo.get_or_create(db, ten_phu)
    mon_an_repo.replace_nguyen_lieu(db, mon.idMonAn, [(chinh.idNguyenLieu, True), (phu.idNguyenLieu, False)])
    db.commit()


def _them_mon(db, id_dm, ten="Bún bò Huế", *, co_nguyen_lieu=True, trang_thai="active", **fields):
    mon = MonAn(idDanhMucMonAn=id_dm, tenMon=ten, tenChuanHoa=ten.casefold(), trangThai=trang_thai, **fields)
    db.add(mon)
    db.commit()
    if co_nguyen_lieu:
        _gan_nguyen_lieu(db, mon, "Bún tươi")
    return mon


def _chay(db, **kwargs):
    return dinh_duong_service.chay(sessionmaker(bind=db.get_bind()), **kwargs)


def test_tinh_co_trong_so_tra_nhan_va_khong_goi_lai(client, db_session, danh_muc, gemini_gia):
    mon = _them_mon(db_session, danh_muc, lanTraDinhDuong=datetime.now(timezone.utc).replace(tzinfo=None))
    assert client.get(f"/api/v1/mon-an/{mon.idMonAn}").json()["dinhDuong"] is None
    assert not gemini_gia["goi"]
    assert _chay(db_session)["daLuu"] == 1  # dấu vết cũ từ Serper không trì hoãn lần Gemini đầu tiên
    assert gemini_gia["goi"][0][0]["nguyenLieu"] == [
        {"stt": 1, "ten": "Thịt bò", "laThanhPhanChinh": True},
        {"stt": 2, "ten": "Bún tươi", "laThanhPhanChinh": False},
    ]
    db_session.refresh(mon)
    assert mon.nguonDinhDuong is None
    assert mon.chiTietUocTinhDinhDuong["ketQua"]["model"] == "model-gia"
    assert [phan["khoiLuongG"] for phan in mon.chiTietUocTinhDinhDuong["ketQua"]["thanhPhan"]] == [60, 40]
    r = client.get(f"/api/v1/mon-an/{mon.idMonAn}")
    assert r.status_code == 200
    assert r.json()["dinhDuong"] == {
        "khoiLuongG": 100, "nangLuongKcal": 140, "damG": 14, "carbohydrateG": None, "chatBeoG": 3.4,
        "nguon": "Gemini (model-gia)", "loaiNguon": "uoc_tinh_ai", "nhan": "Ước tính AI",
    }
    assert _chay(db_session, ids_mon=[mon.idMonAn])["daLuu"] == 0
    assert len(gemini_gia["goi"]) == 1


def test_gom_lo_va_bo_qua_mon_co_nguon_hoac_thieu_nguyen_lieu(client, db_session, danh_muc, gemini_gia):
    mon_co_nguon = _them_mon(db_session, danh_muc, "Cơm hến", nangLuongKcal=291, nguonDinhDuong=_URL)
    _them_mon(db_session, danh_muc, "Món chưa xác minh", trang_thai="unverified")
    _them_mon(db_session, danh_muc, "Món chưa có nguyên liệu", co_nguyen_lieu=False)
    for i in range(6):
        _them_mon(db_session, danh_muc, f"Món thử {i}")
    assert _chay(db_session)["daLuu"] == 6
    assert [len(lo) for lo in gemini_gia["goi"]] == [5, 1]
    assert {m["tenMon"] for lo in gemini_gia["goi"] for m in lo} == {f"Món thử {i}" for i in range(6)}
    dd = client.get(f"/api/v1/mon-an/{mon_co_nguon.idMonAn}").json()["dinhDuong"]
    assert dd["nguon"] == _URL and dd["nangLuongKcal"] == 291 and dd["loaiNguon"] == "cong_bo"


@pytest.mark.parametrize("loi", ["don_vi", "khoi_luong", "stt_trung", "so_am", "thieu_tat_ca"])
def test_du_lieu_sai_giu_null_va_gian_lan_thu(client, db_session, danh_muc, gemini_gia, loi):
    mon = _them_mon(db_session, danh_muc)

    def ket_qua(ds):
        item = _item(ds[0])
        a, b = item["thanhPhan"]
        if loi == "don_vi":
            item["donViNangLuong"] = "kJ"
        elif loi == "khoi_luong":
            b["khoiLuongG"] = 20
        elif loi == "stt_trung":
            b["stt"] = a["stt"]
        elif loi == "so_am":
            a["damG"] = -2
        else:
            for cot in ("nangLuongKcal", "damG", "carbohydrateG", "chatBeoG"):
                a[cot] = b[cot] = None
        return [item]

    gemini_gia["ket_qua"] = ket_qua
    assert _chay(db_session)["khongUocTinh"] == 1
    db_session.refresh(mon)
    assert mon.lanTraDinhDuong is not None
    assert client.get(f"/api/v1/mon-an/{mon.idMonAn}").json()["dinhDuong"] is None
    assert _chay(db_session)["khongUocTinh"] == 0
    assert len(gemini_gia["goi"]) == 1


def test_thay_nguyen_lieu_thu_lai_va_giu_ket_qua_neu_gemini_loi(db_session, danh_muc, gemini_gia):
    mon = _them_mon(db_session, danh_muc)
    assert _chay(db_session)["daLuu"] == 1
    db_session.refresh(mon)
    lan_tra = mon.lanTraDinhDuong
    _gan_nguyen_lieu(db_session, mon, "Nước dùng bò")
    gemini_gia["status"] = 503
    assert _chay(db_session)["loiGemini"] == 1
    db_session.refresh(mon)
    assert mon.nangLuongKcal == Decimal(140) and mon.lanTraDinhDuong == lan_tra
    assert len(gemini_gia["goi"]) == 2
    gemini_gia["status"] = 200
    assert _chay(db_session)["daLuu"] == 1
    assert gemini_gia["goi"][2][0]["nguyenLieu"][-1]["ten"] == "Nước dùng bò"


def test_thu_lai_that_bai_theo_han_hoac_id_chi_dinh(db_session, danh_muc, gemini_gia):
    mon = _them_mon(db_session, danh_muc)
    gemini_gia["ket_qua"] = lambda ds: []
    assert _chay(db_session)["khongUocTinh"] == 1
    gemini_gia["ket_qua"] = lambda ds: [_item(dish) for dish in ds]
    assert _chay(db_session)["daLuu"] == 0
    assert _chay(db_session, ids_mon=[mon.idMonAn])["daLuu"] == 1
    mon_khac = _them_mon(db_session, danh_muc, "Bún hến")
    gemini_gia["ket_qua"] = lambda ds: []
    assert _chay(db_session)["khongUocTinh"] == 1
    db_session.refresh(mon_khac)
    mon_khac.lanTraDinhDuong = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=8)
    db_session.commit()
    gemini_gia["ket_qua"] = lambda ds: [_item(dish) for dish in ds]
    assert _chay(db_session)["daLuu"] == 1


def test_het_gio_khi_uoc_tinh_khong_bat_mon_cho_bay_ngay(db_session, danh_muc, gemini_gia, monkeypatch):
    mon = _them_mon(db_session, danh_muc)
    goi = []

    def kiem_tra(_):
        goi.append(True)
        if len(goi) > 1:
            raise HetGioThuThap

    monkeypatch.setattr(dinh_duong_service, "_kiem_tra_han", kiem_tra)
    kq = _chay(db_session, han_chot=1)
    db_session.refresh(mon)
    assert kq["hetGio"] == 1 and kq["chuaTra"] == 1 and kq["khongUocTinh"] == 0
    assert mon.lanTraDinhDuong is None and mon.chiTietUocTinhDinhDuong is None


@pytest.mark.parametrize(("key", "lich", "co_lich"), [
    ("key-gia", "0 4 * * *", True), ("key-gia", "", False), ("", "0 4 * * *", False),
])
def test_worker_len_lich_tra_dinh_duong(monkeypatch, key, lich, co_lich):
    jobs = {}

    class SchedulerGia:
        def __init__(self, *, timezone):
            assert timezone == worker.TZ

        def add_job(self, ham, trigger, *, id, **options):
            jobs[id] = ham, trigger, options

        def start(self):
            pass

    monkeypatch.setattr(settings, "SERPER_API_KEY", "")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", key)
    monkeypatch.setattr(settings, "LICH_DINH_DUONG", lich)
    monkeypatch.setattr(worker, "BlockingScheduler", SchedulerGia)
    monkeypatch.setattr(sys, "argv", ["worker"])
    worker.main()
    for id_tac_vu, loai in (("thu_thap_mon_an", LoaiThuThap.MON_AN), ("thu_thap_dia_diem", LoaiThuThap.DIA_DIEM)):
        ham, _, options = jobs[id_tac_vu]
        assert ham == worker_service.thu_thap and options["args"] == [loai]
    assert jobs["dich_mon_an"][0] == worker_service.dich_mon_an
    assert "next_run_time" not in jobs["dich_mon_an"][2]
    assert ("dinh_duong" in jobs) == co_lich
    if co_lich:
        ham, trigger, options = jobs["dinh_duong"]
        assert ham == worker_service.bo_sung_dinh_duong
        assert str(trigger.timezone) == worker.TZ and options["max_instances"] == 1
        assert "next_run_time" not in options
