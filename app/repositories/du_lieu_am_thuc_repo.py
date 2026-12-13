from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.chuan_hoa import chuan_hoa_ten
from app.core.constants import TrangThaiNoiDung
from app.models.danh_muc_mon_an import DanhMucMonAn
from app.models.dia_diem import DiaDiem
from app.models.mon_an import MonAn


def list_mon_an(
    db: Session,
    *,
    q: str,
    trang_thai: TrangThaiNoiDung | None,
    id_danh_muc: UUID | None,
    page: int,
    size: int,
) -> tuple[list[tuple[MonAn, str | None]], int]:
    stmt = select(MonAn, DanhMucMonAn.tenDanhMuc).outerjoin(
        DanhMucMonAn, MonAn.idDanhMucMonAn == DanhMucMonAn.idDanhMucMonAn
    )
    if q:
        stmt = stmt.where(
            or_(
                MonAn.tenChuanHoa.contains(chuan_hoa_ten(q) or q, autoescape=True),
                MonAn.tenMon.icontains(q, autoescape=True),
            )
        )
    if trang_thai:
        stmt = stmt.where(MonAn.trangThai == trang_thai.value)
    if id_danh_muc:
        stmt = stmt.where(MonAn.idDanhMucMonAn == id_danh_muc)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(MonAn.tenMon, MonAn.idMonAn).offset((page - 1) * size).limit(size))
    return [(mon, ten_danh_muc) for mon, ten_danh_muc in rows], total


def list_dia_diem(
    db: Session,
    *,
    q: str,
    trang_thai: TrangThaiNoiDung | None,
    page: int,
    size: int,
) -> tuple[list[DiaDiem], int]:
    stmt = select(DiaDiem)
    if q:
        stmt = stmt.where(
            or_(DiaDiem.tenDiaDiem.icontains(q, autoescape=True), DiaDiem.diaChi.icontains(q, autoescape=True))
        )
    if trang_thai:
        stmt = stmt.where(DiaDiem.trangThai == trang_thai.value)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(DiaDiem.tenDiaDiem, DiaDiem.idDiaDiem).offset((page - 1) * size).limit(size))
    return list(rows), total
