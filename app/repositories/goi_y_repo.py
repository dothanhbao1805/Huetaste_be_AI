from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.goi_y import GoiY
from app.models.ngu_canh import NguCanh


def create_ngu_canh(db: Session, **fields) -> NguCanh:
    nc = NguCanh(**fields)
    db.add(nc)
    db.flush()
    return nc


def create_goi_y(db: Session, **fields) -> GoiY:
    gy = GoiY(**fields)
    db.add(gy)
    db.flush()
    return gy


def vi_tri_gan_nhat(db: Session, id_nguoi_dung) -> tuple[float, float] | None:
    """Tọa độ của lần gợi ý gần nhất có vị trí, để gợi ý theo thời tiết đúng nơi người dùng hay ở."""
    nc = db.scalar(
        select(NguCanh)
        .where(NguCanh.idNguoiDung == id_nguoi_dung, NguCanh.viDo.is_not(None), NguCanh.kinhDo.is_not(None))
        .order_by(NguCanh.thoiDiem.desc())
        .limit(1)
    )
    return (float(nc.viDo), float(nc.kinhDo)) if nc else None
