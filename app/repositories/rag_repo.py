import uuid
from collections import defaultdict
from collections.abc import Collection
from typing import Literal

from sqlalchemy import delete, exists, select
from sqlalchemy.orm import Session

from app.core.constants import TrangThaiNoiDung
from app.models.danh_muc_mon_an import DanhMucMonAn
from app.models.dia_diem import DiaDiem
from app.models.mon_an import MonAn
from app.models.mon_an_dia_diem import MonAnDiaDiem
from app.models.vector_noi_dung import VectorNoiDung

LoaiTaiLieu = Literal["mon_an", "dia_diem"]
_ACTIVE = TrangThaiNoiDung.ACTIVE.value
_COT_ID = {"mon_an": VectorNoiDung.idMonAn, "dia_diem": VectorNoiDung.idDiaDiem}


def list_mon(
    db: Session, *, sau_id: uuid.UUID | None, size: int, ids: Collection[uuid.UUID] | None = None
) -> list[tuple[MonAn, str]]:
    stmt = (
        select(MonAn, DanhMucMonAn.tenDanhMuc)
        .join(DanhMucMonAn, DanhMucMonAn.idDanhMucMonAn == MonAn.idDanhMucMonAn)
        .where(MonAn.trangThai == _ACTIVE)
        .order_by(MonAn.idMonAn)
        .limit(size)
    )
    if ids is not None:
        stmt = stmt.where(MonAn.idMonAn.in_(ids))
    if sau_id is not None:
        stmt = stmt.where(MonAn.idMonAn > sau_id)
    return [(mon, danh_muc) for mon, danh_muc in db.execute(stmt.execution_options(populate_existing=True))]


def list_quan(
    db: Session, *, sau_id: uuid.UUID | None, size: int, ids: Collection[uuid.UUID] | None = None
) -> list[DiaDiem]:
    stmt = select(DiaDiem).where(DiaDiem.trangThai == _ACTIVE).order_by(DiaDiem.idDiaDiem).limit(size)
    if ids is not None:
        stmt = stmt.where(DiaDiem.idDiaDiem.in_(ids))
    if sau_id is not None:
        stmt = stmt.where(DiaDiem.idDiaDiem > sau_id)
    return list(db.scalars(stmt.execution_options(populate_existing=True)))


def ten_mon_theo_quan(db: Session, ids: Collection[uuid.UUID]) -> dict[uuid.UUID, list[str]]:
    stmt = (
        select(MonAnDiaDiem.idDiaDiem, MonAn.tenMon)
        .join(MonAn, MonAn.idMonAn == MonAnDiaDiem.idMonAn)
        .where(MonAnDiaDiem.idDiaDiem.in_(ids), MonAn.trangThai == _ACTIVE)
        .order_by(MonAnDiaDiem.laMonDacTrung.desc(), MonAn.tenMon, MonAn.idMonAn)
    )
    out: dict[uuid.UUID, list[str]] = defaultdict(list)
    for id_quan, ten_mon in db.execute(stmt):
        out[id_quan].append(ten_mon)
    return out


def ban_ghi(db: Session, loai: LoaiTaiLieu, ids: Collection[uuid.UUID]) -> dict[uuid.UUID, VectorNoiDung]:
    cot = _COT_ID[loai]
    stmt = select(cot, VectorNoiDung).where(cot.in_(ids))
    return dict(db.execute(stmt).tuples().all())


def luu(
    db: Session, loai: LoaiTaiLieu, id_noi_dung: uuid.UUID, ban_ghi: VectorNoiDung | None,
    *, ma_bam: str, model: str, vector: bytes,
) -> None:
    if ban_ghi is None:
        ban_ghi = VectorNoiDung(**{_COT_ID[loai].key: id_noi_dung})
        db.add(ban_ghi)
    ban_ghi.maBam = ma_bam
    ban_ghi.model = model
    ban_ghi.vector = vector


def list_vector(
    db: Session, loai: LoaiTaiLieu, model: str, ids: Collection[uuid.UUID] | None,
) -> list[tuple[uuid.UUID, bytes]]:
    cot = _COT_ID[loai]
    bang, id_goc = (MonAn, MonAn.idMonAn) if loai == "mon_an" else (DiaDiem, DiaDiem.idDiaDiem)
    stmt = (
        select(cot, VectorNoiDung.vector)
        .join(bang, id_goc == cot)
        .where(bang.trangThai == _ACTIVE, VectorNoiDung.model == model)
    )
    if ids is not None:
        stmt = stmt.where(cot.in_(ids))
    return [(id_, vector) for id_, vector in db.execute(stmt)]


def xoa_khong_active(db: Session) -> None:
    for bang, id_goc, id_vector in (
        (MonAn, MonAn.idMonAn, VectorNoiDung.idMonAn),
        (DiaDiem, DiaDiem.idDiaDiem, VectorNoiDung.idDiaDiem),
    ):
        con_active = exists().where(id_goc == id_vector, bang.trangThai == _ACTIVE)
        db.execute(delete(VectorNoiDung).where(id_vector.is_not(None), ~con_active))
