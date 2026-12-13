import uuid

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.thong_bao import ThongBao


def create(db: Session, **fields) -> ThongBao:
    tb = ThongBao(**fields)
    db.add(tb)
    db.flush()
    return tb


def co_khoa(db: Session, id_nguoi_dung: uuid.UUID, khoa: str) -> bool:
    stmt = select(ThongBao.idThongBao).where(ThongBao.idNguoiDung == id_nguoi_dung, ThongBao.khoaChongTrung == khoa)
    return db.scalar(stmt) is not None


def list_of_user(db: Session, id_nguoi_dung: uuid.UUID, page: int, size: int) -> tuple[list[ThongBao], int]:
    dk = ThongBao.idNguoiDung == id_nguoi_dung
    total = db.scalar(select(func.count()).select_from(ThongBao).where(dk)) or 0
    # cùng giây thì thứ tự theo id để phân trang ổn định
    stmt = (
        select(ThongBao)
        .where(dk)
        .order_by(ThongBao.ngayTao.desc(), ThongBao.idThongBao.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    return list(db.scalars(stmt)), total


def dem_chua_doc(db: Session, id_nguoi_dung: uuid.UUID) -> int:
    stmt = select(func.count()).select_from(ThongBao).where(
        ThongBao.idNguoiDung == id_nguoi_dung, ThongBao.daDoc.is_(False)
    )
    return db.scalar(stmt) or 0


def get_of_user(db: Session, id_nguoi_dung: uuid.UUID, id_thong_bao: uuid.UUID) -> ThongBao | None:
    tb = db.get(ThongBao, id_thong_bao)
    return tb if tb is not None and tb.idNguoiDung == id_nguoi_dung else None


def doc_tat_ca(db: Session, id_nguoi_dung: uuid.UUID) -> None:
    db.execute(
        update(ThongBao)
        .where(ThongBao.idNguoiDung == id_nguoi_dung, ThongBao.daDoc.is_(False))
        .values(daDoc=True)
    )
