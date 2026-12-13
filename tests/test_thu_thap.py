"""Pipeline thu thập với Gemini/Wikipedia/Serper giả (monkeypatch), chạy trên SQLite."""
import json
import time
from datetime import datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.constants import LoaiThuThap
from app.core.exceptions import ExternalServiceError
from app.models import CheDoAn, DiaDiem, MonAn, MonAnDiaDiem, MonAnSoThich, NguyenLieu, SoThich
from app.repositories import anh_repo, mon_an_repo
from app.services import (
    admin_thu_thap_service, dich_mon_an_service, gemini_service, kiem_tra_anh_service, llm_service,
    serper_service, thu_thap_service, wikipedia_service,
)
from tests.conftest import auth_header

WIKI = {
    "Bún bò Huế": {"pageid": 1, "extract": "Bún bò Huế là đặc sản của Huế, nước dùng cay nồng."},
    "Bánh bèo": {"pageid": 2, "extract": "Bánh bèo là món bánh nổi tiếng ở Huế."},
}


def _tag(ten, danh_muc="Bún - Bánh canh - Mì", che_do=()):
    return {
        "tenMon": ten,
        "moTa": f"Mô tả {ten}",
        "danhMuc": danh_muc,
        "nguyenLieu": [{"ten": "Bún", "nhom": "tinh bột", "laThanhPhanChinh": True}, {"ten": "Sả", "laThanhPhanChinh": False}],
        "buoiPhuHop": ["sang", "trua", "khong_hop_le"],
        "thoiTietPhuHop": ["lanh", "mua"],
        "giaThamKhaoTu": 35000,
        "giaThamKhaoDen": 60000,
        "vi": [{"ten": "Cay", "trongSo": 0.9}, {"ten": "Vị lạ", "trongSo": 1}],
        "kieu": ["Món nước"],
        "cheDoAn": list(che_do),
    }


@pytest.fixture()
def gia_lap(monkeypatch):
    """Trả về dict để test đổi danh sách món Gemini đề xuất và đọc lại prompt."""
    state = {"danh_sach": [], "prompts": [], "places": {}, "anh": {}, "tim_anh": []}

    def fake_llm(prompt, schema, **kw):
        state["prompts"].append(prompt)
        state.setdefault("thu_tu", []).append(kw.get("thu_tu"))
        if "moTa" not in schema["items"]["properties"]:
            return state["danh_sach"]
        return [_tag(line.split(": ", 1)[1]) for line in prompt.splitlines() if line.startswith("### Món")]

    def fake_tim_trang(tu_khoa, so_ket_qua=5):
        for ten, info in WIKI.items():
            if tu_khoa.lower().startswith(ten.lower()[:6]):
                return [{"title": ten, "pageid": info["pageid"]}]
        return []

    def fake_noi_dung(pageid):
        for ten, info in WIKI.items():
            if info["pageid"] == pageid:
                return {**info, "title": ten, "url": f"https://vi.wikipedia.org/wiki/{pageid}", "anh": "https://img/x.jpg"}
        return None

    def fake_places(tu_khoa, vi_do, kinh_do, so_ket_qua=10):
        # dữ liệu mẫu viết theo dạng JSON của Serper, đi qua chuan_hoa như code thật
        return [serper_service.chuan_hoa(p) for p in state["places"].get(tu_khoa, [])]

    def fake_anh(tu_khoa, so_anh=10):
        state["tim_anh"].append(tu_khoa)
        return [serper_service.chuan_hoa_anh(a) for a in state["anh"].get(tu_khoa, [])]

    monkeypatch.setattr(serper_service, "tim_anh", fake_anh)
    monkeypatch.setattr(llm_service, "generate_json", fake_llm)
    monkeypatch.setattr(wikipedia_service, "tim_trang", fake_tim_trang)
    monkeypatch.setattr(wikipedia_service, "lay_noi_dung", fake_noi_dung)
    monkeypatch.setattr(serper_service, "tim_quan", fake_places)
    return state


def _dem(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_thu_thap_mon_an_xac_minh_va_khong_trung(db_session, gia_lap):
    gia_lap["danh_sach"] = [
        {"tenMon": "Bún bò Huế", "tenGoiKhac": ["Bún bò"], "danhMuc": "Bún - Bánh canh - Mì"},
        {"tenMon": "Bánh bèo", "danhMuc": "Bánh Huế"},
        {"tenMon": "bún bò  HUẾ", "danhMuc": "Bún - Bánh canh - Mì"},  # Gemini lặp trong cùng danh sách
        {"tenMon": "Món bịa đặt", "danhMuc": "Ăn vặt"},
    ]
    tk = thu_thap_service.thu_thap_mon_an(db_session, 10)
    assert tk == {"deXuat": 3, "moi": 3, "capNhat": 0, "chuaXacMinh": 1, "loi": 0, "anhMon": 0}
    # bước liệt kê món và bước trích tag dùng thứ tự nhà cung cấp riêng
    from app.core.config import settings

    assert gia_lap["thu_tu"][0] == settings.LLM_THU_TU_DANH_SACH
    assert set(gia_lap["thu_tu"][1:]) == {settings.LLM_THU_TU_TAG}

    mons = {m.tenMon: m for m in db_session.scalars(select(MonAn)).all()}
    assert mons["Bún bò Huế"].trangThai == "active" and mons["Bún bò Huế"].maWikipedia == 1
    assert mons["Bún bò Huế"].tenChuanHoa == "bun bo hue"
    assert mons["Bún bò Huế"].nguonThamKhao.endswith("/1")
    assert mons["Bún bò Huế"].buoiPhuHop == "sang,trua"  # giá trị ngoài enum bị bỏ
    assert mons["Món bịa đặt"].trangThai == "unverified" and mons["Món bịa đặt"].maWikipedia is None
    # tag: chỉ nhận vị trong danh sách cho phép
    assert {s.tenSoThich for s in db_session.scalars(select(SoThich)).all()} == {"Cay", "Món nước"}
    assert _dem(db_session, NguyenLieu) == 2

    # Lần 2: Gemini đề xuất lại món cũ + tên gọi khác trỏ cùng bài Wikipedia -> không sinh bản ghi mới
    gia_lap["danh_sach"] = [
        {"tenMon": "Bún bò Huế", "danhMuc": "Bún - Bánh canh - Mì"},
        {"tenMon": "Bún bò", "danhMuc": "Bún - Bánh canh - Mì"},
    ]
    tk2 = thu_thap_service.thu_thap_mon_an(db_session, 10)
    assert tk2["moi"] == 0 and tk2["capNhat"] == 1  # "Bún bò Huế" bị bỏ ngay, "Bún bò" gộp theo pageid
    assert _dem(db_session, MonAn) == 3
    assert _dem(db_session, NguyenLieu) == 2 and _dem(db_session, MonAnSoThich) == 6
    # prompt lần 2 đã gửi kèm danh sách món có sẵn
    assert "Bún bò Huế" in gia_lap["prompts"][-2] and "KHÔNG lặp lại" in gia_lap["prompts"][-2]


def test_thu_thap_mon_chay_tao_che_do_an(db_session, gia_lap, monkeypatch):
    gia_lap["danh_sach"] = [{"tenMon": "Bánh bèo", "danhMuc": "Bánh Huế"}]
    monkeypatch.setattr(
        llm_service,
        "generate_json",
        lambda prompt, schema, **_: gia_lap["danh_sach"]
        if "moTa" not in schema["items"]["properties"]
        else [_tag("Bánh bèo", "Bánh Huế", che_do=["Ăn chay", "Không tồn tại"])],
    )
    thu_thap_service.thu_thap_mon_an(db_session, 5)
    assert [c.tenCheDo for c in db_session.scalars(select(CheDoAn)).all()] == ["Ăn chay"]


def _place(pid, ten, lat=16.47, lng=107.59, rating=4.6):
    return {
        "placeId": pid,
        "title": ten,
        "address": "Huế",
        "latitude": lat,
        "longitude": lng,
        "rating": rating,
        "ratingCount": 120,
        "priceLevel": "₫",
        "openingHours": {"Thứ Hai": "6:00–22:00"},
        "thumbnailUrl": f"https://lh5.googleusercontent.com/{pid}",
    }


def test_thu_thap_dia_diem_khong_trung(db_session, gia_lap):
    gia_lap["danh_sach"] = [
        {"tenMon": "Bún bò Huế", "danhMuc": "Bún - Bánh canh - Mì"},
        {"tenMon": "Bánh bèo", "danhMuc": "Bánh Huế"},
    ]
    thu_thap_service.thu_thap_mon_an(db_session, 5)
    gia_lap["places"] = {
        "Bún bò Huế": [_place("p1", "Bún bò Huế O Phượng"), _place("p9", "Quán Đà Nẵng", 16.05, 108.2)],
        "Bánh bèo Huế": [_place("p1", "Bún bò Huế O Phượng"), _place("p2", "Bánh bèo Bà Đỏ")],
    }
    for _ in range(2):  # chạy 2 lần vẫn không trùng
        tk = thu_thap_service.thu_thap_dia_diem(db_session, 8)
    assert tk["quanMoi"] == 0 and tk["quanCapNhat"] == 3
    assert _dem(db_session, DiaDiem) == 2  # p9 ngoài bán kính Huế bị loại
    assert _dem(db_session, MonAnDiaDiem) == 3
    p1 = db_session.scalar(select(DiaDiem).where(DiaDiem.maGooglePlace == "p1"))
    # rating Google lưu riêng; chưa có đánh giá app nên điểm trung bình = rating Google
    assert float(p1.diemGoogle) == 4.6 and p1.soDanhGiaGoogle == 120
    assert p1.mucGia == 1 and float(p1.diemTrungBinh) == 4.6 and p1.hinhAnh == "https://lh5.googleusercontent.com/p1"
    assert json.loads(p1.gioMoCua) == ["Thứ Hai: 6:00–22:00"]
    dac_trung = db_session.scalars(select(MonAnDiaDiem.laMonDacTrung).where(MonAnDiaDiem.idDiaDiem == p1.idDiaDiem)).all()
    assert sorted(dac_trung) == [False, True]  # quán tên "Bún bò Huế..." là đặc trưng cho bún bò


def test_tim_quan_xac_minh_mon_unverified_nho_quan_mang_ten_mon(db_session, gia_lap):
    """Món Huế không có bài Wikipedia (unverified) được bật lên khi Google Maps có quán mang tên món."""
    gia_lap["danh_sach"] = [
        {"tenMon": "Bánh canh Nam Phổ", "danhMuc": "Bún - Bánh canh - Mì"},
        {"tenMon": "Bánh ép Huế", "danhMuc": "Bánh Huế"},
        {"tenMon": "Món bịa đặt", "danhMuc": "Ăn vặt"},
    ]
    thu_thap_service.thu_thap_mon_an(db_session, 5)
    assert {m.trangThai for m in db_session.scalars(select(MonAn))} == {"unverified"}
    gia_lap["places"] = {
        "Bánh canh Nam Phổ Huế": [_place("p1", "Bánh canh Nam Phổ Bà Đợi")],
        "Bánh ép Huế": [_place("p2", "Bánh ép Bà Đỏ")],  # bỏ đuôi "Huế" khi so tên
        "Món bịa đặt Huế": [_place("p3", "Quán cơm gần đó")],  # Maps luôn trả quán, nhưng không mang tên món
    }
    tk = thu_thap_service.thu_thap_dia_diem(db_session, 8)
    assert tk["monXacMinh"] == 2 and tk["monDaXet"] == 3
    trang_thai = {m.tenMon: m.trangThai for m in db_session.scalars(select(MonAn))}
    assert trang_thai == {"Bánh canh Nam Phổ": "active", "Bánh ép Huế": "active", "Món bịa đặt": "unverified"}


def test_het_gio_o_buoc_mon_an_dung_truoc_lo_dau(db_session, gia_lap):
    gia_lap["danh_sach"] = [{"tenMon": "Bún bò Huế", "danhMuc": "Bún - Bánh canh - Mì"}]
    tk = thu_thap_service.thu_thap_mon_an(db_session, 5, han_chot=time.monotonic() - 1)  # mốc đã qua
    assert tk["hetGio"] == 1 and tk["daXuLy"] == 0 and tk["deXuat"] == 1 and tk["moi"] == 0
    assert _dem(db_session, MonAn) == 0


def test_het_gio_o_buoc_dia_diem_uu_tien_mon_chua_co_quan(db_session, gia_lap, monkeypatch):
    gia_lap["danh_sach"] = [
        {"tenMon": "Bún bò Huế", "danhMuc": "Bún - Bánh canh - Mì"},
        {"tenMon": "Bánh bèo", "danhMuc": "Bánh Huế"},
    ]
    thu_thap_service.thu_thap_mon_an(db_session, 5)
    gia_lap["places"] = {"Bánh bèo Huế": [_place("p2", "Bánh bèo Bà Đỏ")]}
    thu_thap_service.thu_thap_dia_diem(db_session, 8)  # chỉ "Bánh bèo" có quán
    assert [m.tenMon for m in mon_an_repo.list_uu_tien_chua_co_quan(db_session)] == ["Bún bò Huế", "Bánh bèo"]

    gia_lap["places"]["Bún bò Huế"] = [_place("p1", "Bún bò Huế O Phượng")]
    lan = iter([False, True])  # hết giờ ngay sau món đầu tiên
    monkeypatch.setattr(thu_thap_service, "_het_gio", lambda _: next(lan))
    tk = thu_thap_service.thu_thap_dia_diem(db_session, 8, han_chot=1.0)
    assert tk["hetGio"] == 1 and tk["daXuLy"] == 1 and tk["tongMon"] == 2 and tk["monDaXet"] == 1
    # món chưa có quán được làm trước: "Bún bò Huế" đã có quán p1
    assert db_session.scalar(select(DiaDiem).where(DiaDiem.maGooglePlace == "p1")) is not None


def test_chay_gioi_han_thoi_gian_bo_buoc_dia_diem(db_session, monkeypatch):
    han_chot_nhan = []

    def mon_an_gia(db, so_mon, han_chot=None):
        han_chot_nhan.append(han_chot)
        return {"deXuat": 3, "hetGio": 1, "daXuLy": 0}

    def dia_diem_gia(*_):
        raise AssertionError("hết giờ ở bước món thì không được chạy bước quán")

    monkeypatch.setattr(thu_thap_service, "thu_thap_mon_an", mon_an_gia)
    monkeypatch.setattr(thu_thap_service, "thu_thap_dia_diem", dia_diem_gia)
    monkeypatch.setattr(thu_thap_service, "_het_gio", lambda han_chot: han_chot is not None)
    kq = thu_thap_service.chay(
        LoaiThuThap.TAT_CA, 3, session_factory=lambda: _KhongDong(db_session), toi_da_phut=5
    )
    assert kq == {"monAn": {"deXuat": 3, "hetGio": 1, "daXuLy": 0}, "hetGio": True}
    assert han_chot_nhan[0] is not None

    # worker/CLI không truyền giới hạn -> han_chot None, không bao giờ hết giờ
    han_chot_nhan.clear()
    monkeypatch.setattr(
        thu_thap_service, "thu_thap_mon_an", lambda db, so_mon, han_chot=None: han_chot_nhan.append(han_chot) or {"moi": 1}
    )
    kq = thu_thap_service.chay(LoaiThuThap.MON_AN, 3, session_factory=lambda: _KhongDong(db_session))
    assert han_chot_nhan == [None] and "hetGio" not in kq


def test_admin_xem_ket_qua_va_chi_tiet_lan_chay(client, admin_user, user_token, db_session, gia_lap, monkeypatch):
    monkeypatch.setattr(thu_thap_service, "_lan_cuoi", None)
    url = "/api/v1/admin/thu-thap"
    assert client.get(f"{url}/ket-qua", headers=auth_header(user_token)).status_code == 403
    token = client.post(
        "/api/v1/auth/admin/login", json={"email": "admin@test.com", "matKhau": "adminpass123"}
    ).json()["accessToken"]
    h = auth_header(token)
    assert client.get(f"{url}/ket-qua", headers=h).json() == {"monAn": [], "diaDiem": []}

    gia_lap["danh_sach"] = [
        {"tenMon": "Bún bò Huế", "danhMuc": "Bún - Bánh canh - Mì"},
        {"tenMon": "Món bịa đặt", "danhMuc": "Ăn vặt"},
    ]
    gia_lap["places"] = {"Bún bò Huế": [_place("p1", "Bún bò Huế O Phượng")]}
    thu_thap_service.chay(LoaiThuThap.TAT_CA, 5, session_factory=lambda: _KhongDong(db_session))

    kq = client.get(f"{url}/ket-qua", headers=h).json()
    mon = {m["tenMon"]: m for m in kq["monAn"]}
    assert {(t, m["moi"], m["trangThai"]) for t, m in mon.items()} == {
        ("Bún bò Huế", True, "active"),
        ("Món bịa đặt", True, "unverified"),
    }
    assert [(d["tenDiaDiem"], d["moi"]) for d in kq["diaDiem"]] == [("Bún bò Huế O Phượng", True)]

    # món unverified: API công khai ẩn (404) nhưng admin xem được chi tiết
    id_bia = mon["Món bịa đặt"]["idMonAn"]
    assert client.get(f"/api/v1/mon-an/{id_bia}").status_code == 404
    ct = client.get(f"{url}/mon-an/{id_bia}", headers=h).json()
    assert ct["tenMon"] == "Món bịa đặt" and ct["trangThai"] == "unverified"
    ct_quan = client.get(f"{url}/dia-diem/{kq['diaDiem'][0]['idDiaDiem']}", headers=h).json()
    assert ct_quan["trangThai"] == "active" and [m["monAn"]["tenMon"] for m in ct_quan["monAn"]] == ["Bún bò Huế"]
    gia_khong_co = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"{url}/mon-an/{gia_khong_co}", headers=h).status_code == 404
    assert client.get(f"{url}/dia-diem/{gia_khong_co}", headers=h).status_code == 404

    # lần chạy sau (món cũ chỉ được cập nhật) không tính món đã có là mới; ghi nhận chỉ trong chay()
    gia_lap["danh_sach"] = [{"tenMon": "Bún bò Huế", "danhMuc": "Bún - Bánh canh - Mì"}]
    thu_thap_service.thu_thap_mon_an(db_session, 5)  # ngoài chay(): không ghi vào kết quả
    assert client.get(f"{url}/ket-qua", headers=h).json() == kq


@pytest.mark.parametrize(("loai", "loi_gemini"), [
    ("mon_an", False), ("tat_ca", False), ("dia_diem", False), ("mon_an", True),
])
def test_admin_tra_dinh_duong_cac_mon_moi_sau_luu(client, admin_user, db_session, gia_lap, monkeypatch, loai, loi_gemini):
    url = "/api/v1/admin/thu-thap"
    token = client.post(
        "/api/v1/auth/admin/login", json={"email": "admin@test.com", "matKhau": "adminpass123"}
    ).json()["accessToken"]
    headers = auth_header(token)
    sessions = sessionmaker(bind=db_session.get_bind())
    monkeypatch.setattr(thu_thap_service, "_lan_cuoi", None)
    monkeypatch.setattr(admin_thu_thap_service, "chay", lambda loai, so_mon, han: thu_thap_service.chay(
        loai, so_mon, session_factory=sessions, tra_dinh_duong_mon_moi=True, han_chot_tuyet_doi=han,
    ))
    monkeypatch.setattr(settings, "SERPER_API_KEY", "key-gia")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "key-gia")
    gia_lap["danh_sach"] = [{"tenMon": "Bún bò Huế", "danhMuc": "Bún - Bánh canh - Mì"}]
    thu_thap_service.thu_thap_mon_an(db_session, 5)
    gia_lap["danh_sach"] = [
        {"tenMon": ten, "danhMuc": "Bánh Huế"}
        for ten in ("Bún bò", "Bánh bèo", "Bánh khoái", "Món bịa đặt")
    ]
    gia_lap["places"] = {"Bánh khoái Huế": [_place("p1", "Bánh khoái Lạc Thiện")]}
    su_kien = []

    def uoc_tinh_gia(prompt, schema, **kw):
        ds = json.loads(prompt.split("\n", 1)[1])
        ket_qua = []
        with sessions() as db:
            for mon in ds:
                ten = mon["tenMon"]
                assert db.scalar(select(MonAn.trangThai).where(MonAn.tenMon == ten)) == "active"
                su_kien.append(ten)
                ket_qua.append({
                    "idMonAn": mon["idMonAn"], "donViKhoiLuong": "g", "donViNangLuong": "kcal",
                    "thanhPhan": [
                        {"stt": nl["stt"], "khoiLuongG": 100 if i == 0 else 0, "nangLuongKcal": 130}
                        for i, nl in enumerate(mon["nguyenLieu"])
                    ],
                })
        if loi_gemini:
            raise ExternalServiceError("Gemini lỗi", "GEMINI_ERROR")
        return ket_qua, "model-gia"

    def dich_gia(*args, **kwargs):
        pytest.fail("Lượt admin giao bản dịch cho worker định kỳ")

    tim_quan = serper_service.tim_quan

    def tim_quan_gia(*args, **kwargs):
        if args[0] == "Bánh khoái Huế":
            su_kien.append("xác minh Bánh khoái")
        return tim_quan(*args, **kwargs)

    monkeypatch.setattr(gemini_service, "generate_json_co_model", uoc_tinh_gia)
    monkeypatch.setattr(dich_mon_an_service, "chay", dich_gia)
    monkeypatch.setattr(serper_service, "tim_quan", tim_quan_gia)
    r = client.post(url, json={"loai": loai, "soMon": 5}, headers=headers)
    assert r.status_code == 202
    ket_qua = client.get(f"{url}/trang-thai", headers=headers).json()["lanCuoi"]["ketQua"]
    if loai == "dia_diem":
        assert su_kien == [] and "dinhDuong" not in ket_qua
        return

    mong_doi = {"Bánh bèo", "Bánh khoái"} if loai == "tat_ca" else {"Bánh bèo"}
    if loai == "tat_ca":
        assert su_kien.pop(0) == "xác minh Bánh khoái"
    assert set(su_kien) == mong_doi and len(su_kien) == len(mong_doi)
    assert ket_qua["dinhDuong"]["daLuu"] == (0 if loi_gemini else 2 if loai == "tat_ca" else 1)
    assert ket_qua["dinhDuong"]["loiGemini"] == int(loi_gemini)
    db_session.expire_all()
    cac_mon = {mon.tenMon: mon for mon in db_session.scalars(select(MonAn))}
    assert all(mon.chiTietUocTinhDinhDuong is None for mon in cac_mon.values() if mon.tenMon not in mong_doi)
    for ten in ("Bánh bèo", "Bánh khoái") if loai == "tat_ca" else ("Bánh bèo",):
        ct = client.get(f"/api/v1/mon-an/{cac_mon[ten].idMonAn}").json()
        if loi_gemini:
            assert ct["dinhDuong"] is None and cac_mon[ten].lanTraDinhDuong is None
        else:
            assert ct["dinhDuong"]["nangLuongKcal"] == 130
            assert ct["dinhDuong"]["nhan"] == "Ước tính AI"


def _tien_trinh_cham(loai, so_mon, han, gui):
    with gui:
        gui.send((False, {"giaiDoan": "dinh_duong", "ketQua": {
            "monAn": {"moi": 1}, "dinhDuong": {"daLuu": 0, "chuaTra": 1},
        }}))
        time.sleep(30)


def test_luot_admin_ngat_tien_trinh_cham_va_giu_tien_do(monkeypatch):
    monkeypatch.setattr(admin_thu_thap_service, "_chay_tien_trinh", _tien_trinh_cham)
    monkeypatch.setattr(thu_thap_service, "_lan_cuoi", {
        "loai": LoaiThuThap.MON_AN, "soMon": 1, "batDau": datetime.now(), "ketThuc": None,
    })
    han = time.monotonic() + 15  # tính cả khởi động tiến trình spawn trên Windows
    admin_thu_thap_service.chay(LoaiThuThap.MON_AN, 1, han)
    assert time.monotonic() < han + 0.5
    lan_cuoi = thu_thap_service._lan_cuoi
    assert lan_cuoi["ketThuc"] is not None
    assert lan_cuoi["ketQua"] == {
        "monAn": {"moi": 1}, "dinhDuong": {"daLuu": 0, "chuaTra": 1}, "hetGio": True,
    }


def test_ten_mon_trong_ten_quan():
    khop = thu_thap_service.ten_mon_trong_ten_quan
    assert khop("Bánh ép Huế", "Bánh ép Bà Đỏ") and khop("Bún bò Huế", "BÚN BÒ HUẾ O Phượng")
    assert not khop("Chè Huế", "Chè bắp Cồn Hến")  # "Chè Huế" không bị rút còn "chè"
    assert not khop("Bánh bèo", "Bánh bèoxx")  # so nguyên từ


def test_chay_dung_khi_thieu_key(db_session, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")
    kq = thu_thap_service.chay(LoaiThuThap.MON_AN, 5, session_factory=lambda: _KhongDong(db_session))
    assert "GROQ_API_KEY hoặc GEMINI_API_KEY" in kq["loi"]


class _KhongDong:
    """Bọc session test để `with session_factory() as db` không đóng session dùng chung."""

    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self.db

    def __exit__(self, *_):
        return False


def test_unique_db_chan_trung_khi_tra_cuu_bo_sot(db_session, gia_lap, monkeypatch):
    """Mô phỏng 2 lần chạy đua nhau: lần tra cứu đầu không thấy món nhưng DB đã có -> unique chặn,
    savepoint rollback rồi chuyển sang cập nhật, không sinh bản ghi trùng."""
    from app.repositories import mon_an_repo

    gia_lap["danh_sach"] = [{"tenMon": "Món bịa đặt", "danhMuc": "Ăn vặt"}]
    thu_thap_service.thu_thap_mon_an(db_session, 5)

    goc = mon_an_repo.get_by_ten_chuan_hoa
    lan_goi = {"n": 0}

    def bo_sot_lan_dau(db, keys):
        lan_goi["n"] += 1
        return None if lan_goi["n"] == 1 else goc(db, keys)

    monkeypatch.setattr(mon_an_repo, "get_by_ten_chuan_hoa", bo_sot_lan_dau)
    monkeypatch.setattr(mon_an_repo, "list_ten_chuan_hoa", lambda db: set())
    tk = thu_thap_service.thu_thap_mon_an(db_session, 5)
    assert tk["moi"] == 0 and tk["capNhat"] == 1 and tk["loi"] == 0
    assert _dem(db_session, MonAn) == 1



def _anh(url, tieu_de, rong=800):
    return {"imageUrl": url, "thumbnailUrl": url + "?t", "title": tieu_de, "source": "site.vn", "imageWidth": rong}


def test_thu_thap_nhieu_anh_cho_mon_va_quan(db_session, gia_lap):
    gia_lap["danh_sach"] = [{"tenMon": "Bún bò Huế", "danhMuc": "Bún - Bánh canh - Mì"}]
    gia_lap["anh"] = {
        "Bún bò Huế món ăn": [
            _anh("https://a/1.jpg", "Bún bò Huế ngon"),
            _anh("https://a/1.jpg", "Bún bò Huế ngon"),  # trùng URL
            _anh("https://a/2.jpg", "Cơm hến"),  # lạc đề
            _anh("https://a/3.jpg", "Bún bò Huế chuẩn vị", rong=100),  # quá nhỏ
            _anh("ftp://a/4.jpg", "Bún bò Huế"),  # không phải http(s)
            _anh("https://a/5.jpg", "BÚN BÒ HUẾ O Phượng"),
        ],
        "Bún bò Huế O Phượng Huế": [_anh("https://q/1.jpg", "Bún bò Huế O Phượng - menu")],
    }
    tk = thu_thap_service.thu_thap_mon_an(db_session, 5)
    assert tk["anhMon"] == 2
    mon = db_session.scalar(select(MonAn))
    assert [a.url for a in anh_repo.list_mon(db_session, mon.idMonAn)] == ["https://a/1.jpg", "https://a/5.jpg"]
    assert mon.hinhAnh == "https://img/x.jpg"  # ảnh bìa Wikipedia giữ nguyên

    # chạy lại: món đã đủ ảnh nên không tốn thêm lượt Serper Images
    so_lan = len(gia_lap["tim_anh"])
    assert thu_thap_service.thu_thap_mon_an(db_session, 5)["anhMon"] == 0
    assert len(gia_lap["tim_anh"]) == so_lan

    gia_lap["places"] = {"Bún bò Huế": [_place("p1", "Bún bò Huế O Phượng")]}
    tk = thu_thap_service.thu_thap_dia_diem(db_session, 8)
    assert tk["anhQuan"] == 2  # thumbnail Maps + 1 ảnh Serper
    dd = db_session.scalar(select(DiaDiem))
    assert [a.url for a in anh_repo.list_dia_diem(db_session, dd.idDiaDiem)] == [
        "https://lh5.googleusercontent.com/p1",
        "https://q/1.jpg",
    ]
    assert dd.hinhAnh == "https://lh5.googleusercontent.com/p1"


def test_loi_tim_anh_khong_lam_hong_viec_luu_mon(db_session, gia_lap, monkeypatch):
    from app.core.exceptions import ExternalServiceError

    def loi(*_a, **_k):
        raise ExternalServiceError("Serper lỗi", "SERPER_NOT_CONFIGURED")

    monkeypatch.setattr(serper_service, "tim_anh", loi)
    gia_lap["danh_sach"] = [{"tenMon": "Bún bò Huế", "danhMuc": "Bún - Bánh canh - Mì"}]
    tk = thu_thap_service.thu_thap_mon_an(db_session, 5)
    assert tk["moi"] == 1 and tk["loi"] == 0 and tk["anhMon"] == 0
    assert _dem(db_session, MonAn) == 1


def test_tat_thu_thap_anh(db_session, gia_lap, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "THU_THAP_ANH_BAT", False)
    gia_lap["danh_sach"] = [{"tenMon": "Bún bò Huế", "danhMuc": "Bún - Bánh canh - Mì"}]
    thu_thap_service.thu_thap_mon_an(db_session, 5)
    assert gia_lap["tim_anh"] == []


def _gia_lap_kiem_tra(monkeypatch, **ket_qua_theo_url):
    """Mặc định ảnh tốt; khoá là URL trong dict `ket_qua`."""
    ket_qua = ket_qua_theo_url["ket_qua"]
    monkeypatch.setattr(kiem_tra_anh_service, "kiem_tra", lambda url: ket_qua.get(url, kiem_tra_anh_service.OK))


_KHOA_ANH_MON = "Bún bò Huế món ăn"
_ANH_WIKI = "https://img/x.jpg"
_MON_BUN_BO = [{"tenMon": "Bún bò Huế", "danhMuc": "Bún - Bánh canh - Mì"}]


def _url_gallery(db, mon):
    return [a.url for a in anh_repo.list_mon(db, mon.idMonAn)]


def test_bo_qua_anh_app_khong_tai_duoc(db_session, gia_lap, monkeypatch):
    _gia_lap_kiem_tra(monkeypatch, ket_qua={"https://a/hong.jpg": kiem_tra_anh_service.HONG})
    gia_lap["danh_sach"] = _MON_BUN_BO
    gia_lap["anh"] = {
        _KHOA_ANH_MON: [
            _anh("https://a/hong.jpg", "Bún bò Huế"),
            _anh("http://a/cleartext.jpg", "Bún bò Huế"),
            _anh("https://a/tot.jpg", "Bún bò Huế"),
        ]
    }
    thu_thap_service.thu_thap_mon_an(db_session, 5)
    assert _url_gallery(db_session, db_session.scalar(select(MonAn))) == ["https://a/tot.jpg"]


def test_anh_wikipedia_hong_thi_lay_bia_tu_gallery(db_session, gia_lap, monkeypatch):
    _gia_lap_kiem_tra(monkeypatch, ket_qua={_ANH_WIKI: kiem_tra_anh_service.HONG})
    gia_lap["danh_sach"] = _MON_BUN_BO
    gia_lap["anh"] = {_KHOA_ANH_MON: [_anh("https://a/1.jpg", "Bún bò Huế")]}
    thu_thap_service.thu_thap_mon_an(db_session, 5)
    assert db_session.scalar(select(MonAn)).hinhAnh == "https://a/1.jpg"


def test_da_du_anh_van_dien_bia_con_trong_ma_khong_ton_serper(db_session, gia_lap, monkeypatch):
    gia_lap["danh_sach"] = _MON_BUN_BO
    gia_lap["anh"] = {_KHOA_ANH_MON: [_anh("https://a/1.jpg", "Bún bò Huế"), _anh("https://a/2.jpg", "Bún bò Huế")]}
    thu_thap_service.thu_thap_mon_an(db_session, 5)
    mon = db_session.scalar(select(MonAn))
    mon.hinhAnh = None
    db_session.commit()
    so_lan = len(gia_lap["tim_anh"])

    assert thu_thap_service._luu_anh_mon(db_session, mon) == 0
    assert mon.hinhAnh == "https://a/1.jpg"
    assert len(gia_lap["tim_anh"]) == so_lan


def test_anh_maps_hong_khong_duoc_luu(db_session, gia_lap, monkeypatch):
    anh_maps = "https://lh5.googleusercontent.com/p1"
    _gia_lap_kiem_tra(monkeypatch, ket_qua={anh_maps: kiem_tra_anh_service.HONG})
    gia_lap["danh_sach"] = _MON_BUN_BO
    thu_thap_service.thu_thap_mon_an(db_session, 5)
    gia_lap["places"] = {"Bún bò Huế": [_place("p1", "Bún bò Huế O Phượng")]}
    gia_lap["anh"] = {"Bún bò Huế O Phượng Huế": [_anh("https://q/1.jpg", "Bún bò Huế O Phượng")]}
    thu_thap_service.thu_thap_dia_diem(db_session, 8)
    dd = db_session.scalar(select(DiaDiem))
    assert [a.url for a in anh_repo.list_dia_diem(db_session, dd.idDiaDiem)] == ["https://q/1.jpg"]
    assert dd.hinhAnh == "https://q/1.jpg"


@pytest.fixture()
def mon_co_anh_hong(db_session, gia_lap, monkeypatch):
    """Món có bìa hỏng, gallery gồm 1 ảnh hỏng và 1 ảnh lỗi tạm thời."""
    gia_lap["danh_sach"] = _MON_BUN_BO
    ds = [_anh("https://a/hong.jpg", "Bún bò Huế"), _anh("https://a/tam.jpg", "Bún bò Huế")]
    gia_lap["anh"] = {_KHOA_ANH_MON: ds}
    thu_thap_service.thu_thap_mon_an(db_session, 5)
    gia_lap["anh"][_KHOA_ANH_MON] = [*ds, _anh("https://a/moi.jpg", "Bún bò Huế")]
    _gia_lap_kiem_tra(
        monkeypatch,
        ket_qua={
            _ANH_WIKI: kiem_tra_anh_service.HONG,
            "https://a/hong.jpg": kiem_tra_anh_service.HONG,
            "https://a/tam.jpg": kiem_tra_anh_service.TAM_THOI,
        },
    )
    return db_session.scalar(select(MonAn))


def test_don_anh_hong_mac_dinh_khong_doi_du_lieu(db_session, gia_lap, mon_co_anh_hong):
    so_lan = len(gia_lap["tim_anh"])
    tk = thu_thap_service.don_anh_hong(db_session)
    assert (tk["anhDaXet"], tk["anhHong"], tk["biaHong"], tk["canBoSung"]) == (2, 1, 1, 1)
    assert mon_co_anh_hong.hinhAnh == _ANH_WIKI
    assert _url_gallery(db_session, mon_co_anh_hong) == ["https://a/hong.jpg", "https://a/tam.jpg"]
    assert len(gia_lap["tim_anh"]) == so_lan


def test_don_anh_hong_ap_dung(db_session, gia_lap, mon_co_anh_hong):
    tk = thu_thap_service.don_anh_hong(db_session, ap_dung=True)
    assert tk["anhBoSung"] == 1 and tk["biaTrong"] == 0
    # ảnh lỗi tạm thời được giữ, ảnh hỏng không bị thêm lại khi tìm bổ sung
    assert _url_gallery(db_session, mon_co_anh_hong) == ["https://a/tam.jpg", "https://a/moi.jpg"]
    assert mon_co_anh_hong.hinhAnh == "https://a/tam.jpg"


def test_don_anh_hong_giu_bia_loi_tam_thoi(db_session, gia_lap, monkeypatch):
    gia_lap["danh_sach"] = _MON_BUN_BO
    thu_thap_service.thu_thap_mon_an(db_session, 5)
    _gia_lap_kiem_tra(monkeypatch, ket_qua={_ANH_WIKI: kiem_tra_anh_service.TAM_THOI})
    tk = thu_thap_service.don_anh_hong(db_session, ap_dung=True)
    assert tk["biaHong"] == 0
    assert db_session.scalar(select(MonAn)).hinhAnh == _ANH_WIKI


def test_chuan_hoa_anh_serper():
    a = serper_service.chuan_hoa_anh(
        {"imageUrl": "https://x/a.jpg", "thumbnailUrl": "https://t/a", "title": "T", "source": "x.vn", "imageWidth": 640}
    )
    assert a == {
        "url": "https://x/a.jpg", "thumbnail": "https://t/a", "nguon": "x.vn", "tieuDe": "T", "rong": 640, "cao": None
    }


def test_chuan_hoa_ket_qua_serper():
    p = serper_service.chuan_hoa(
        {
            "title": "Bún bò O Phượng",
            "address": "Huế",
            "latitude": 16.47,
            "longitude": 107.59,
            "rating": 4.5,
            "priceLevel": "₫₫",
            "phoneNumber": "0234 123",
            "openingHours": {"Thứ Hai": "6:00–22:00"},
            "thumbnailUrl": "https://lh5.googleusercontent.com/x",
            "cid": 123456,
        }
    )
    assert p["id"] == "123456" and p["ten"] == "Bún bò O Phượng" and p["mucGia"] == 2
    assert p["gioMoCua"] == ["Thứ Hai: 6:00–22:00"] and p["anh"].startswith("https://")
    # placeId được ưu tiên hơn cid; mức giá dạng khoảng tiền không quy đổi được -> None
    p2 = serper_service.chuan_hoa({"placeId": "ChIJabc", "cid": "1", "priceLevel": "1–100.000 ₫"})
    assert p2["id"] == "ChIJabc" and p2["mucGia"] is None and p2["gioMoCua"] is None
