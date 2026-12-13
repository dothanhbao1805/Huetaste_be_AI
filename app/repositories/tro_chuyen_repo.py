import uuid
from datetime import datetime

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models.cuoc_tro_chuyen import CuocTroChuyen
from app.models.goi_y import GoiY
from app.models.tin_nhan import TinNhan

# Cùng 1 lượt trả lời dùng chung `ngayTao` (MySQL TIMESTAMP chỉ chính xác tới giây) nên xếp thêm theo vai trò:
# người dùng -> câu trả lời -> thẻ gợi ý
_THU_TU_LOAI = case(
    (TinNhan.nguoiGui == "NGUOI_DUNG", 0),
    (TinNhan.loaiNoiDung == "goi_y", 2),
    else_=1,
)


def get_cuoc(db: Session, id_cuoc: uuid.UUID, id_nguoi_dung: uuid.UUID) -> CuocTroChuyen | None:
    return db.scalar(
        select(CuocTroChuyen).where(
            CuocTroChuyen.idCuocTroChuyen == id_cuoc, CuocTroChuyen.idNguoiDung == id_nguoi_dung
        )
    )


def create_cuoc(db: Session, **fields) -> CuocTroChuyen:
    cuoc = CuocTroChuyen(**fields)
    db.add(cuoc)
    db.flush()
    return cuoc


def delete_cuoc(db: Session, cuoc: CuocTroChuyen) -> None:
    # TinNhan có ON DELETE CASCADE ở DB; xóa tay để SQLite (test, không bật FK) cũng sạch
    for tn in db.scalars(select(TinNhan).where(TinNhan.idCuocTroChuyen == cuoc.idCuocTroChuyen)).all():
        db.delete(tn)
    db.delete(cuoc)
    db.flush()


def list_cuoc(db: Session, id_nguoi_dung: uuid.UUID, page: int, size: int) -> tuple[list[CuocTroChuyen], int]:
    stmt = select(CuocTroChuyen).where(CuocTroChuyen.idNguoiDung == id_nguoi_dung)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(
        stmt.order_by(CuocTroChuyen.ngayTao.desc(), CuocTroChuyen.idCuocTroChuyen)
        .offset((page - 1) * size)
        .limit(size)
    ).all()
    return list(items), total


def create_tin_nhan(db: Session, ngay_tao: datetime, **fields) -> TinNhan:
    tn = TinNhan(ngayTao=ngay_tao, **fields)
    db.add(tn)
    db.flush()
    return tn


def lich_su_text(db: Session, id_cuoc: uuid.UUID, gioi_han: int) -> list[TinNhan]:
    """`gioi_han` tin text gần nhất, theo thứ tự thời gian."""
    stmt = (
        select(TinNhan)
        .where(TinNhan.idCuocTroChuyen == id_cuoc, TinNhan.loaiNoiDung == "text")
        .order_by(TinNhan.ngayTao.desc(), _THU_TU_LOAI.desc())
        .limit(gioi_han)
    )
    return list(reversed(db.scalars(stmt).all()))


def count_tin_nhan(db: Session, id_cuoc: uuid.UUID) -> int:
    return db.scalar(select(func.count()).select_from(TinNhan).where(TinNhan.idCuocTroChuyen == id_cuoc)) or 0


def list_tin_nhan(
    db: Session, id_cuoc: uuid.UUID, page: int, size: int
) -> tuple[list[tuple[TinNhan, GoiY | None]], int]:
    stmt = (
        select(TinNhan, GoiY)
        .outerjoin(GoiY, GoiY.idGoiY == TinNhan.idGoiY)
        .where(TinNhan.idCuocTroChuyen == id_cuoc)
    )
    total = count_tin_nhan(db, id_cuoc)
    rows = db.execute(
        stmt.order_by(TinNhan.ngayTao, _THU_TU_LOAI, GoiY.loaiGoiY.desc(), GoiY.thuHang, TinNhan.idTinNhan)
        .offset((page - 1) * size)
        .limit(size)
    ).all()
    return [(tn, gy) for tn, gy in rows], total
