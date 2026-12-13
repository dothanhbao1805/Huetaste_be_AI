from uuid import UUID

from sqlalchemy.orm import Session

from app.core.constants import TrangThaiNoiDung
from app.repositories import du_lieu_am_thuc_repo
from app.schemas.common import Page
from app.schemas.du_lieu_am_thuc import DiaDiemAdminOut, MonAnAdminOut


def list_mon_an(
    db: Session,
    *,
    q: str | None,
    trang_thai: TrangThaiNoiDung | None,
    id_danh_muc: UUID | None,
    page: int,
    size: int,
) -> Page[MonAnAdminOut]:
    rows, total = du_lieu_am_thuc_repo.list_mon_an(
        db, q=(q or "").strip(), trang_thai=trang_thai, id_danh_muc=id_danh_muc, page=page, size=size
    )
    items = [
        MonAnAdminOut(
            idMonAn=mon.idMonAn, tenMon=mon.tenMon, hinhAnh=mon.hinhAnh,
            tenDanhMuc=ten_danh_muc, trangThai=mon.trangThai,
        )
        for mon, ten_danh_muc in rows
    ]
    return Page[MonAnAdminOut](items=items, total=total, page=page, size=size)


def list_dia_diem(
    db: Session,
    *,
    q: str | None,
    trang_thai: TrangThaiNoiDung | None,
    page: int,
    size: int,
) -> Page[DiaDiemAdminOut]:
    rows, total = du_lieu_am_thuc_repo.list_dia_diem(
        db, q=(q or "").strip(), trang_thai=trang_thai, page=page, size=size
    )
    items = [
        DiaDiemAdminOut(
            idDiaDiem=quan.idDiaDiem, tenDiaDiem=quan.tenDiaDiem, diaChi=quan.diaChi,
            anhUrl=quan.hinhAnh, trangThai=quan.trangThai,
        )
        for quan in rows
    ]
    return Page[DiaDiemAdminOut](items=items, total=total, page=page, size=size)
