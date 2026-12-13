import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.su_kien_admin import MocSuKienAdmin, SuKienAdmin

SO_SU_KIEN_LUU = 10_000


def ghi(db: Session, loai: str, id_bao_cao: uuid.UUID) -> None:
    # Khóa bộ đếm đến khi commit để lần đọc theo ID không bỏ qua giao dịch chưa commit.
    moc = db.get_one(MocSuKienAdmin, 1, with_for_update=True, populate_existing=True)
    moc.soThuTu += 1
    db.add(SuKienAdmin(idSuKienAdmin=moc.soThuTu, loai=loai, idBaoCao=id_bao_cao))
    if moc.soThuTu > SO_SU_KIEN_LUU:
        db.execute(delete(SuKienAdmin).where(SuKienAdmin.idSuKienAdmin <= moc.soThuTu - SO_SU_KIEN_LUU))


def moc_hien_tai(db: Session) -> int:
    return db.get_one(MocSuKienAdmin, 1).soThuTu


def doc_sau(db: Session, moc: int) -> list[SuKienAdmin]:
    stmt = (
        select(SuKienAdmin)
        .where(SuKienAdmin.idSuKienAdmin > moc)
        .order_by(SuKienAdmin.idSuKienAdmin)
        .limit(100)
    )
    return list(db.scalars(stmt))
