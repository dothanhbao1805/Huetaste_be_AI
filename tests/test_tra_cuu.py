from decimal import Decimal
import uuid
import time
from datetime import datetime

from app.core.config import settings
from app.core.constants import LoaiThuThap
from app.models import DiaDiem
from app.repositories import anh_repo
from app.services import admin_thu_thap_service, thu_thap_service
from tests.conftest import auth_header
from tests.du_lieu_mau import tao_du_lieu

API = "/api/v1"


def test_danh_muc_va_tim_mon(client, db_session):
    du_lieu = tao_du_lieu(db_session)
    assert {d["tenDanhMuc"] for d in client.get(f"{API}/danh-muc").json()} >= {"Bánh Huế"}

    r = client.get(f"{API}/mon-an", params={"q": "bun bo"}).json()  # gõ không dấu
    assert r["total"] == 1 and r["items"][0]["tenMon"] == "Bún bò Huế"
    assert r["items"][0]["buoiPhuHop"] == ["sang", "trua"] and r["items"][0]["giaThamKhaoTu"] == 40000

    r = client.get(f"{API}/mon-an", params={"nguyenLieu": "tôm"}).json()
    assert [m["tenMon"] for m in r["items"]] == ["Bánh bèo"]

    # món unverified không hiện trong danh sách và chi tiết
    all_items = client.get(f"{API}/mon-an", params={"size": 100}).json()
    assert all_items["total"] == 3
    assert client.get(f"{API}/mon-an/{du_lieu['bi_an'].idMonAn}").status_code == 404


def test_chi_tiet_mon(client, db_session):
    du_lieu = tao_du_lieu(db_session)
    r = client.get(f"{API}/mon-an/{du_lieu['bun_bo'].idMonAn}")
    assert r.status_code == 200
    d = r.json()
    assert d["danhMuc"]["tenDanhMuc"] == "Bún - Bánh canh - Mì"
    assert d["nguyenLieu"][0]["tenNguyenLieu"] == "Thịt bò"
    assert {t["tenSoThich"] for t in d["soThich"]} == {"Cay", "Món nước"}
    assert d["diaDiem"][0]["diaDiem"]["tenDiaDiem"] == "Bún bò O Phượng" and d["diaDiem"][0]["giaBan"] == 40000
    assert client.get(f"{API}/mon-an/{uuid.uuid4()}").json()["code"] == "MON_AN_NOT_FOUND"


def test_chi_tiet_tra_nhieu_anh(client, db_session):
    du_lieu = tao_du_lieu(db_session)
    mon, quan = du_lieu["bun_bo"], du_lieu["xa"]
    mon.hinhAnh = "https://img/bia.jpg"
    anh_repo.them_mon(db_session, mon.idMonAn, {"url": "https://img/1.jpg", "nguon": "site.vn"})
    anh_repo.them_mon(db_session, mon.idMonAn, {"url": "https://img/2.jpg"})
    anh_repo.them_dia_diem(db_session, quan.idDiaDiem, {"url": "https://img/q1.jpg"})
    db_session.commit()

    d = client.get(f"{API}/mon-an/{mon.idMonAn}").json()
    # ảnh bìa đứng đầu, sau đó là ảnh phụ theo thứ tự thu thập
    assert [a["url"] for a in d["anh"]] == ["https://img/bia.jpg", "https://img/1.jpg", "https://img/2.jpg"]
    assert d["anh"][1]["nguon"] == "site.vn"
    q = client.get(f"{API}/dia-diem/{quan.idDiaDiem}").json()
    assert [a["url"] for a in q["anh"]] == ["https://img/q1.jpg"]


def test_tim_dia_diem_theo_khoang_cach(client, db_session):
    du_lieu = tao_du_lieu(db_session)
    r = client.get(f"{API}/dia-diem", params={"viDo": 16.4637, "kinhDo": 107.5909, "banKinhKm": 5}).json()
    assert [d["tenDiaDiem"] for d in r["items"]] == ["Bún bò O Phượng", "Bánh bèo Bà Đỏ"]
    assert r["items"][0]["khoangCachKm"] < r["items"][1]["khoangCachKm"]

    r = client.get(f"{API}/dia-diem", params={"viDo": 16.4637, "kinhDo": 107.5909, "banKinhKm": 1}).json()
    assert r["total"] == 1
    assert client.get(f"{API}/dia-diem", params={"viDo": 16.4}).json()["code"] == "INVALID_LOCATION"

    r = client.get(f"{API}/dia-diem", params={"idMonAn": str(du_lieu["bun_bo"].idMonAn)}).json()
    assert [d["tenDiaDiem"] for d in r["items"]] == ["Bún bò O Phượng"]

    chi_tiet = client.get(f"{API}/dia-diem/{du_lieu['xa'].idDiaDiem}").json()
    assert chi_tiet["anhUrl"] == "https://lh5.googleusercontent.com/p_xa" and chi_tiet["monAn"][0]["monAn"]["tenMon"] == "Bánh bèo"



def test_dia_diem_noi_bat(client, db_session):
    def quan(ten, diem, so_luot=10, anh="https://img/a.jpg", trang_thai="active"):
        return DiaDiem(
            tenDiaDiem=ten,
            diemTrungBinh=Decimal(diem) if diem else None,
            soDanhGiaGoogle=so_luot,
            hinhAnh=anh,
            trangThai=trang_thai,
        )

    db_session.add_all(
        [
            quan("It luot", "5.0", so_luot=1),
            quan("Nhieu luot", "4.6", so_luot=1000),
            quan("Binh thuong A", "3.5"),
            quan("Binh thuong B", "3.5"),
            quan("Binh thuong C", "3.5"),
            quan("Khong anh", "4.9", so_luot=2000, anh=None),
            quan("Da an", "5.0", so_luot=5000, trang_thai="hidden"),
            quan("Chua co diem", None, so_luot=5000),
        ]
    )
    db_session.commit()

    r = client.get(f"{API}/dia-diem/noi-bat")  # không cần token và không bị route /{id_dia_diem} bắt
    assert r.status_code == 200
    body = r.json()
    assert [d["tenDiaDiem"] for d in body["items"]] == [
        "Nhieu luot", "It luot", "Binh thuong A", "Binh thuong B", "Binh thuong C",
    ]
    assert body["total"] == 6 and body["page"] == 1 and body["size"] == 5
    assert all(d["khoangCachKm"] is None for d in body["items"])

    r = client.get(f"{API}/dia-diem/noi-bat", params={"size": 20}).json()
    assert r["items"][-1]["tenDiaDiem"] == "Khong anh"  # quán không ảnh xếp sau dù điểm cao

    assert len(client.get(f"{API}/dia-diem/noi-bat", params={"size": 2}).json()["items"]) == 2
    assert client.get(f"{API}/dia-diem/noi-bat", params={"size": 21}).status_code == 422
    assert client.get(f"{API}/dia-diem/{r['items'][0]['idDiaDiem']}").status_code == 200


def test_so_thich_cua_toi(client, db_session, user_token):
    du_lieu = tao_du_lieu(db_session)
    h = auth_header(user_token)
    assert client.get(f"{API}/users/me/so-thich", headers=h).json() == []
    body = {"soThich": [{"idSoThich": str(du_lieu["cay"].idSoThich), "mucDo": 4}]}
    r = client.put(f"{API}/users/me/so-thich", json=body, headers=h)
    assert r.status_code == 200 and r.json()[0]["mucDo"] == 4

    body = {"soThich": [{"idSoThich": str(du_lieu["ngot"].idSoThich), "mucDo": 2}]}  # PUT thay toàn bộ
    assert [s["tenSoThich"] for s in client.put(f"{API}/users/me/so-thich", json=body, headers=h).json()] == ["Ngọt"]

    sai = {"soThich": [{"idSoThich": str(uuid.uuid4()), "mucDo": 3}]}
    assert client.put(f"{API}/users/me/so-thich", json=sai, headers=h).status_code == 404
    lap = {"soThich": [{"idSoThich": str(du_lieu["cay"].idSoThich)}] * 2}
    assert client.put(f"{API}/users/me/so-thich", json=lap, headers=h).status_code == 400
    qua_muc = {"soThich": [{"idSoThich": str(du_lieu["cay"].idSoThich), "mucDo": 6}]}
    assert client.put(f"{API}/users/me/so-thich", json=qua_muc, headers=h).status_code == 422
    assert client.get(f"{API}/users/me/so-thich").status_code == 401


def test_admin_thu_thap(client, admin_user, user_token, monkeypatch):
    goi = []
    monkeypatch.setattr(thu_thap_service, "_lan_cuoi", None)
    monkeypatch.setattr(settings, "THU_THAP_TOI_DA_PHUT", 12)

    def chay_gia(loai, so_mon, han_chot):
        goi.append((loai, so_mon, han_chot - time.monotonic()))
        thu_thap_service._lan_cuoi["ketThuc"] = datetime.now()

    monkeypatch.setattr(admin_thu_thap_service, "chay", chay_gia)
    assert client.post(f"{API}/admin/thu-thap", json={}, headers=auth_header(user_token)).status_code == 403

    token = client.post(
        f"{API}/auth/admin/login", json={"email": "admin@test.com", "matKhau": "adminpass123"}
    ).json()["accessToken"]
    h = auth_header(token)
    for body in ({"loai": "tat_ca", "soMon": 6}, {"loai": "mon_an", "soMon": 11}):
        assert client.post(f"{API}/admin/thu-thap", json=body, headers=h).status_code == 422
    assert not goi
    for body in ({"loai": "tat_ca", "soMon": 5}, {"loai": "mon_an", "soMon": 10},
                 {"loai": "tat_ca"}, {"loai": "mon_an"}, {"loai": "dia_diem", "soMon": 120}):
        assert client.post(f"{API}/admin/thu-thap", json=body, headers=h).status_code == 202
    assert [(loai, so_mon) for loai, so_mon, _ in goi] == [
        ("tat_ca", 5), ("mon_an", 10), ("tat_ca", 5), ("mon_an", 10), ("dia_diem", None),
    ]
    assert all(0 < con_lai <= 300 for _, _, con_lai in goi)


def test_admin_thu_thap_trang_thai(client, admin_user, user_token, db_session, monkeypatch):
    monkeypatch.setattr(thu_thap_service, "_lan_cuoi", None)  # biến module, không để test khác làm bẩn
    url = f"{API}/admin/thu-thap/trang-thai"
    assert client.get(url, headers=auth_header(user_token)).status_code == 403
    token = client.post(
        f"{API}/auth/admin/login", json={"email": "admin@test.com", "matKhau": "adminpass123"}
    ).json()["accessToken"]
    h = auth_header(token)
    assert client.get(url, headers=h).json() == {"dangChay": False, "lanCuoi": None}

    def mon_an_gia(db, so_mon, han_chot=None):
        # giữa lúc chạy: trạng thái "đang chạy" và POST mới bị chặn 409 thay vì bỏ qua im lặng
        r = client.get(url, headers=h).json()
        assert r["dangChay"] and r["lanCuoi"]["ketThuc"] is None and r["lanCuoi"]["soMon"] == 3
        r = client.post(f"{API}/admin/thu-thap", json={}, headers=h)
        assert r.status_code == 409 and r.json()["code"] == "THU_THAP_DANG_CHAY"
        return {"moi": 1}

    monkeypatch.setattr(thu_thap_service, "thu_thap_mon_an", mon_an_gia)
    thu_thap_service.chay(LoaiThuThap.MON_AN, 3, session_factory=lambda: _KhongDong(db_session))

    lan_cuoi = client.get(url, headers=h).json()["lanCuoi"]
    assert lan_cuoi["loai"] == "mon_an" and lan_cuoi["ketThuc"] and lan_cuoi["ketQua"] == {"monAn": {"moi": 1}}
    assert client.get(url, headers=h).json()["dangChay"] is False


class _KhongDong:
    """Bọc session test để `with session_factory() as db` trong chay() không đóng session dùng chung."""

    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self.db

    def __exit__(self, *_):
        return False


def test_tim_mon_so_quan_tieu_bieu_va_sap_xep(client, db_session):
    tao_du_lieu(db_session)
    r = client.get(f"{API}/mon-an", params={"sapXep": "pho_bien"}).json()
    assert [(m["tenMon"], m["soQuan"], m["laMonTieuBieu"]) for m in r["items"]] == [
        ("Bánh bèo", 2, True),
        ("Bún bò Huế", 1, True),
        ("Chè bắp", 0, False),
    ]
    r = client.get(f"{API}/mon-an", params={"sapXep": "gia_thap"}).json()
    assert [m["tenMon"] for m in r["items"]] == ["Chè bắp", "Bánh bèo", "Bún bò Huế"]
    r = client.get(f"{API}/mon-an").json()  # mặc định theo tên như trước
    assert [m["tenMon"] for m in r["items"]] == ["Bánh bèo", "Bún bò Huế", "Chè bắp"]
    assert client.get(f"{API}/mon-an", params={"sapXep": "moi_nhat"}).status_code == 422


def test_tim_mon_bo_quan_an_khi_dem(client, db_session):
    du_lieu = tao_du_lieu(db_session)
    du_lieu["xa"].trangThai = "hidden"
    db_session.commit()
    r = client.get(f"{API}/mon-an", params={"q": "banh beo"}).json()
    # quán xa bị ẩn: còn 1 quán, mà ở quán còn lại món không phải món đặc trưng
    assert (r["items"][0]["soQuan"], r["items"][0]["laMonTieuBieu"]) == (1, False)


def test_tim_mon_nhieu_nguyen_lieu_phai_du(client, db_session):
    from app.models import MonAnNguyenLieu

    du_lieu = tao_du_lieu(db_session)
    db_session.add(
        MonAnNguyenLieu(idMonAn=du_lieu["bun_bo"].idMonAn, idNguyenLieu=du_lieu["tom"].idNguyenLieu, laThanhPhanChinh=False)
    )
    db_session.commit()
    r = client.get(f"{API}/mon-an", params={"nguyenLieu": "tôm"}).json()
    assert {m["tenMon"] for m in r["items"]} == {"Bánh bèo", "Bún bò Huế"}
    r = client.get(f"{API}/mon-an", params=[("nguyenLieu", "tôm"), ("nguyenLieu", "thịt bò")]).json()
    assert [m["tenMon"] for m in r["items"]] == ["Bún bò Huế"]


def test_khu_vuc_tu_toa_do():
    from app.core.geo import khu_vuc

    assert khu_vuc(16.4698, 107.5786) == "co_do"  # Đại Nội
    assert khu_vuc(16.4723, 107.5887) == "co_do"  # chợ Đông Ba
    assert khu_vuc(16.4600, 107.5550) == "bo_bac"  # Kim Long
    assert khu_vuc(16.4900, 107.5700) == "bo_bac"  # bắc sông đào Cửa Hậu
    assert khu_vuc(16.4520, 107.5980) == "bo_nam"  # An Cựu
    assert khu_vuc(16.4790, 107.6010) == "bo_nam"  # Vĩ Dạ
    assert khu_vuc(16.4567, 107.5778) == "bo_nam"  # ga Huế
    assert khu_vuc(16.0544, 108.2022) is None  # Đà Nẵng
    assert khu_vuc(None, 107.58) is None


def test_tim_dia_diem_theo_khu_vuc(client, db_session):
    tao_du_lieu(db_session)
    db_session.add(
        DiaDiem(
            tenDiaDiem="Cơm hẻm Đại Nội", viDo=Decimal("16.4698"), kinhDo=Decimal("107.5786"),
            trangThai="active", maGooglePlace="p_co_do",
        )
    )
    db_session.commit()
    tat_ca = client.get(f"{API}/dia-diem").json()["items"]
    assert {d["tenDiaDiem"]: d["khuVuc"] for d in tat_ca} == {
        "Bún bò O Phượng": "bo_nam", "Bánh bèo Bà Đỏ": "bo_bac", "Cơm hẻm Đại Nội": "co_do",
    }
    r = client.get(f"{API}/dia-diem", params={"khuVuc": "bo_bac"}).json()
    assert r["total"] == 1 and r["items"][0]["tenDiaDiem"] == "Bánh bèo Bà Đỏ"
    assert client.get(f"{API}/dia-diem", params={"khuVuc": "bo_tay"}).status_code == 422
