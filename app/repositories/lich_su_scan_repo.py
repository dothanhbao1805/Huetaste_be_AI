import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.lich_su_scan import LichSuScan


def create(db: Session, **fields) -> LichSuScan:
    scan = LichSuScan(**fields)
    db.add(scan)
    db.flush()
    return scan


def get_by_id(db: Session, id_scan: uuid.UUID) -> LichSuScan | None:
    return db.get(LichSuScan, id_scan)


def dem_tu(db: Session, id_nguoi_dung: uuid.UUID, tu: datetime) -> int:
    return db.scalar(
        select(func.count())
        .select_from(LichSuScan)
        .where(LichSuScan.idNguoiDung == id_nguoi_dung, LichSuScan.ngayTao >= tu)
    )


def list_cua_user(db: Session, id_nguoi_dung: uuid.UUID) -> list[LichSuScan]:
    """Các lượt scan chưa bị người dùng xóa, mới nhất trước."""
    return list(
        db.scalars(
            select(LichSuScan)
            .where(LichSuScan.idNguoiDung == id_nguoi_dung, LichSuScan.daXoa.is_(False))
            .order_by(LichSuScan.ngayTao.desc())
        ).all()
    )


def list_khong_gan_mon(db: Session, da_bo_qua: bool | None = False) -> list[LichSuScan]:
    """Các lượt scan không gắn món (món không đặc trưng Huế / không phải món ăn) – để admin thống kê.

    `da_bo_qua`: lọc theo cờ admin đã bỏ qua; `None` = lấy cả hai.
    """
    dieu_kien = [LichSuScan.idMonAn.is_(None)]
    if da_bo_qua is not None:
        dieu_kien.append(LichSuScan.daBoQua.is_(da_bo_qua))
    return list(db.scalars(select(LichSuScan).where(*dieu_kien)).all())
