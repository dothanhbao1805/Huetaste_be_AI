import pytest

from app.models.danh_muc_mon_an import DanhMucMonAn
from app.models.dia_diem import DiaDiem
from app.models.mon_an import MonAn
from tests.conftest import auth_header
from tests.test_admin import _admin_token


@pytest.mark.parametrize("resource", ["mon-an", "dia-diem"])
def test_admin_list_requires_admin(client, user_token, resource):
    url = f"/api/v1/admin/{resource}"
    assert client.get(url).status_code == 401
    response = client.get(url, headers=auth_header(user_token))
    assert response.status_code == 403
    assert response.json()["code"] == "NOT_ADMIN"


def test_admin_list_mon_an(client, admin_user, db_session):
    bun = DanhMucMonAn(tenDanhMuc="Bún")
    banh = DanhMucMonAn(tenDanhMuc="Bánh")
    db_session.add_all([bun, banh])
    db_session.flush()
    db_session.add_all([
        MonAn(tenMon="Bánh bèo", tenChuanHoa="banh beo", idDanhMucMonAn=banh.idDanhMucMonAn, trangThai="active"),
        MonAn(tenMon="Bún bò", tenChuanHoa="bun bo", idDanhMucMonAn=bun.idDanhMucMonAn, trangThai="unverified"),
        MonAn(tenMon="Bún hến", tenChuanHoa="bun hen", idDanhMucMonAn=bun.idDanhMucMonAn, trangThai="hidden"),
    ])
    db_session.commit()
    headers = auth_header(_admin_token(client))
    url = "/api/v1/admin/mon-an"

    response = client.get(url, headers=headers)
    assert response.status_code == 200
    assert response.json()["total"] == 3
    assert [item["trangThai"] for item in response.json()["items"]] == ["active", "unverified", "hidden"]

    params = {"q": " bun ", "idDanhMucMonAn": str(bun.idDanhMucMonAn), "page": 2, "size": 1}
    response = client.get(url, headers=headers, params=params)
    assert response.status_code == 200
    data = response.json()
    assert (data["total"], data["page"], data["size"]) == (2, 2, 1)
    item, = data["items"]
    assert (item["tenMon"], item["tenDanhMuc"], item["trangThai"]) == ("Bún hến", "Bún", "hidden")
    assert client.get(f"/api/v1/admin/thu-thap/mon-an/{item['idMonAn']}", headers=headers).status_code == 200

    filtered = client.get(url, headers=headers, params={"trangThai": "unverified"})
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["tenMon"] == "Bún bò"


def test_admin_list_dia_diem(client, admin_user, db_session):
    db_session.add_all([
        DiaDiem(tenDiaDiem="A", diaChi="12 Chi Lang", trangThai="active"),
        DiaDiem(tenDiaDiem="B", diaChi="34 Chi Lang", trangThai="hidden"),
        DiaDiem(tenDiaDiem="B", trangThai="unverified"),
    ])
    db_session.commit()
    headers = auth_header(_admin_token(client))
    url = "/api/v1/admin/dia-diem"

    response = client.get(url, headers=headers)
    assert response.status_code == 200
    assert response.json()["total"] == 3
    assert {item["trangThai"] for item in response.json()["items"]} == {"active", "unverified", "hidden"}

    params = {"q": "chi lang", "trangThai": "hidden"}
    filtered = client.get(url, headers=headers, params=params)
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    item, = filtered.json()["items"]
    assert item["diaChi"] == "34 Chi Lang"
    assert client.get(f"/api/v1/admin/thu-thap/dia-diem/{item['idDiaDiem']}", headers=headers).status_code == 200

    found_by_name = client.get(url, headers=headers, params={"q": "b", "size": 1, "page": 2})
    assert found_by_name.json()["total"] == 2
    assert len(found_by_name.json()["items"]) == 1
    assert client.get(url, headers=headers, params={"trangThai": "unknown"}).status_code == 422
