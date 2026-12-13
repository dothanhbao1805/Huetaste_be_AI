import uuid
from collections import defaultdict
from collections.abc import Collection
from datetime import datetime
from typing import Any

from sqlalchemy import delete, exists, func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.core.chuan_hoa import chuan_hoa_ten
from app.core.constants import TrangThaiNoiDung
from app.models.danh_gia import DanhGia
from app.models.danh_sach_yeu_thich import DanhSachYeuThich
from app.models.dia_diem import DiaDiem
from app.models.mon_an import MonAn
from app.models.mon_an_che_do_an import MonAnCheDoAn
from app.models.mon_an_dia_diem import MonAnDiaDiem
from app.models.mon_an_nguyen_lieu import MonAnNguyenLieu
from app.models.mon_an_so_thich import MonAnSoThich
from app.models.nguyen_lieu import NguyenLieu
from app.models.so_thich import SoThich

_ACTIVE = TrangThaiNoiDung.ACTIVE.value


def get_by_id(db: Session, id_mon: uuid.UUID) -> MonAn | None:
    return db.get(MonAn, id_mon)


def get_by_wiki(db: Session, page_id: int) -> MonAn | None:
    return db.scalar(select(MonAn).where(MonAn.maWikipedia == page_id))


def get_by_ten_chuan_hoa(db: Session, keys: list[str]) -> MonAn | None:
    if not keys:
        return None
    return db.scalar(select(MonAn).where(MonAn.tenChuanHoa.in_(keys)).limit(1))


def list_ten(db: Session) -> list[str]:
    return list(db.scalars(select(MonAn.tenMon).order_by(MonAn.tenMon)).all())


def list_ten_chuan_hoa(db: Session) -> set[str]:
    return set(db.scalars(select(MonAn.tenChuanHoa)).all())


def create(db: Session, **fields) -> MonAn:
    mon = MonAn(**fields)
    db.add(mon)
    db.flush()
    return mon


def replace_nguyen_lieu(db: Session, id_mon: uuid.UUID, items: list[tuple[uuid.UUID, bool]]) -> None:
    db.execute(delete(MonAnNguyenLieu).where(MonAnNguyenLieu.idMonAn == id_mon))
    for id_nl, chinh in dict(items).items():  # dict: bỏ nguyên liệu lặp
        db.add(MonAnNguyenLieu(idMonAn=id_mon, idNguyenLieu=id_nl, laThanhPhanChinh=chinh))
    db.flush()


def replace_so_thich(db: Session, id_mon: uuid.UUID, items: list[tuple[uuid.UUID, float]]) -> None:
    db.execute(delete(MonAnSoThich).where(MonAnSoThich.idMonAn == id_mon))
    for id_st, trong_so in dict(items).items():
        db.add(MonAnSoThich(idMonAn=id_mon, idSoThich=id_st, trongSo=trong_so))
    db.flush()


def replace_che_do_an(db: Session, id_mon: uuid.UUID, ids: list[uuid.UUID]) -> None:
    db.execute(delete(MonAnCheDoAn).where(MonAnCheDoAn.idMonAn == id_mon))
    for id_cd in set(ids):
        db.add(MonAnCheDoAn(idMonAn=id_mon, idCheDoAn=id_cd))
    db.flush()


def list_active(db: Session) -> list[MonAn]:
    return list(db.scalars(select(MonAn).where(MonAn.trangThai == _ACTIVE).order_by(MonAn.tenMon)).all())


def _chua_co_nguon_dinh_duong() -> ColumnElement[bool]:
    return or_(
        MonAn.nguonDinhDuong.is_(None),
        MonAn.nguonDinhDuong == "",
        MonAn.nangLuongKcal.is_(None) & MonAn.damG.is_(None)
        & MonAn.carbohydrateG.is_(None) & MonAn.chatBeoG.is_(None),
    )


def list_cho_tra_dinh_duong(
    db: Session, *, ids_mon: Collection[uuid.UUID] | None = None
) -> list[tuple[uuid.UUID, str, dict[str, Any] | None, datetime | None]]:
    stmt = select(MonAn.idMonAn, MonAn.tenMon, MonAn.chiTietUocTinhDinhDuong, MonAn.lanTraDinhDuong).where(
        MonAn.trangThai == _ACTIVE,
        _chua_co_nguon_dinh_duong(),
        exists().where(MonAnNguyenLieu.idMonAn == MonAn.idMonAn),
    )
    if ids_mon is not None:
        stmt = stmt.where(MonAn.idMonAn.in_(ids_mon))
    stmt = stmt.order_by(MonAn.lanTraDinhDuong, MonAn.idMonAn)
    return [(r.idMonAn, r.tenMon, r.chiTietUocTinhDinhDuong, r.lanTraDinhDuong) for r in db.execute(stmt)]


def get_de_luu_dinh_duong(db: Session, id_mon: uuid.UUID) -> MonAn | None:
    stmt = select(MonAn).where(
        MonAn.idMonAn == id_mon, MonAn.trangThai == _ACTIVE, _chua_co_nguon_dinh_duong()
    ).with_for_update()
    return db.scalar(stmt)


def _dieu_kien_cho_dich(ids_mon: Collection[uuid.UUID] | None) -> list[ColumnElement[bool]]:
    dieu_kien = [
        MonAn.trangThai == _ACTIVE,
        or_(
            MonAn.tenHienThiEn.is_(None),
            MonAn.moTa.is_not(None) & (MonAn.moTa != "") & MonAn.moTaEn.is_(None),
        ),
    ]
    if ids_mon is not None:
        dieu_kien.append(MonAn.idMonAn.in_(ids_mon))
    return dieu_kien


def list_cho_dich(
    db: Session, *, sau_id: uuid.UUID | None, size: int, ids_mon: Collection[uuid.UUID] | None = None
) -> list[tuple[uuid.UUID, str, str | None]]:
    stmt = select(MonAn.idMonAn, MonAn.tenMon, MonAn.moTa).where(*_dieu_kien_cho_dich(ids_mon))
    if sau_id is not None:
        stmt = stmt.where(MonAn.idMonAn > sau_id)
    return [(row.idMonAn, row.tenMon, row.moTa) for row in db.execute(stmt.order_by(MonAn.idMonAn).limit(size))]


def dem_mon_cho_dich(db: Session, ids_mon: Collection[uuid.UUID] | None = None) -> int:
    stmt = select(func.count()).select_from(MonAn).where(*_dieu_kien_cho_dich(ids_mon))
    return db.scalar(stmt) or 0


def get_de_luu_ban_dich(db: Session, id_mon: uuid.UUID) -> MonAn | None:
    return db.scalar(select(MonAn).where(MonAn.idMonAn == id_mon).with_for_update())


def list_chua_an(db: Session) -> list[MonAn]:
    """Món active + unverified (bỏ món admin ẩn): danh sách ứng viên cho scan ảnh."""
    return list(
        db.scalars(select(MonAn).where(MonAn.trangThai != TrangThaiNoiDung.HIDDEN.value).order_by(MonAn.tenMon)).all()
    )


def list_by_ids(db: Session, ids: list[uuid.UUID]) -> list[MonAn]:
    return list(db.scalars(select(MonAn).where(MonAn.idMonAn.in_(ids))).all()) if ids else []


def list_uu_tien_chua_co_quan(db: Session) -> list[MonAn]:
    """Như list_chua_an nhưng món chưa gắn với quán nào đứng trước: thu thập quán bị giới hạn thời gian
    thì mỗi lần chạy làm thêm phần mới thay vì lặp lại các món đầu bảng chữ cái."""
    co_quan = exists().where(MonAnDiaDiem.idMonAn == MonAn.idMonAn)
    return list(
        db.scalars(
            select(MonAn)
            .where(MonAn.trangThai != TrangThaiNoiDung.HIDDEN.value)
            .order_by(co_quan, MonAn.tenMon)
        ).all()
    )


def _co_nguyen_lieu(ten: str) -> ColumnElement[bool]:
    return exists(
        select(MonAnNguyenLieu.idMonAnNguyenLieu)
        .join(NguyenLieu, NguyenLieu.idNguyenLieu == MonAnNguyenLieu.idNguyenLieu)
        .where(
            MonAnNguyenLieu.idMonAn == MonAn.idMonAn,
            func.lower(NguyenLieu.tenNguyenLieu).contains(ten, autoescape=True),
        )
    )


def ids_co_nguyen_lieu(db: Session, ten: str) -> set[uuid.UUID]:
    stmt = select(MonAn.idMonAn).where(MonAn.trangThai == _ACTIVE, _co_nguyen_lieu(ten.strip().lower()))
    return set(db.scalars(stmt))


def search(
    db: Session,
    *,
    q: str | None,
    id_danh_muc: uuid.UUID | None,
    nguyen_lieu: list[str],
    sap_xep: str,
    page: int,
    size: int,
) -> tuple[list[tuple[MonAn, int, bool]], int]:
    """Trả (món, số quán ACTIVE đang bán, có là món đặc trưng ở quán nào) và tổng số món khớp."""
    so_quan = (
        select(func.count(MonAnDiaDiem.idMonAnDiaDiem))
        .join(DiaDiem, DiaDiem.idDiaDiem == MonAnDiaDiem.idDiaDiem)
        .where(MonAnDiaDiem.idMonAn == MonAn.idMonAn, DiaDiem.trangThai == _ACTIVE)
        .correlate(MonAn)
        .scalar_subquery()
    )
    tieu_bieu = exists(
        select(MonAnDiaDiem.idMonAnDiaDiem)
        .join(DiaDiem, DiaDiem.idDiaDiem == MonAnDiaDiem.idDiaDiem)
        .where(
            MonAnDiaDiem.idMonAn == MonAn.idMonAn,
            MonAnDiaDiem.laMonDacTrung.is_(True),
            DiaDiem.trangThai == _ACTIVE,
        )
    ).correlate(MonAn)
    stmt = select(MonAn, so_quan.label("so_quan"), tieu_bieu.label("tieu_bieu")).where(MonAn.trangThai == _ACTIVE)
    if q:
        stmt = stmt.where(
            or_(
                MonAn.tenChuanHoa.contains(chuan_hoa_ten(q), autoescape=True),
                func.lower(MonAn.tenHienThiEn).contains(q.strip().lower(), autoescape=True),
            )
        )
    if id_danh_muc:
        stmt = stmt.where(MonAn.idDanhMucMonAn == id_danh_muc)
    # mỗi nguyên liệu một điều kiện: món phải có đủ tất cả
    for ten in {t.strip().lower() for t in nguyen_lieu if t.strip()}:
        stmt = stmt.where(_co_nguyen_lieu(ten))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    if sap_xep == "pho_bien":
        thu_tu = (so_quan.desc(), MonAn.tenMon)
    elif sap_xep == "gia_thap":
        thu_tu = (MonAn.giaThamKhaoTu.is_(None), MonAn.giaThamKhaoTu, MonAn.tenMon)
    else:
        thu_tu = (MonAn.tenMon,)
    rows = db.execute(stmt.order_by(*thu_tu, MonAn.idMonAn).offset((page - 1) * size).limit(size)).all()
    return [(r[0], int(r[1] or 0), bool(r[2])) for r in rows], total


def nguyen_lieu_of(db: Session, id_mon: uuid.UUID) -> list[tuple[NguyenLieu, bool]]:
    return nguyen_lieu_theo_mon(db, [id_mon]).get(id_mon, [])


def nguyen_lieu_theo_mon(db: Session, ids_mon: list[uuid.UUID]) -> dict[uuid.UUID, list[tuple[NguyenLieu, bool]]]:
    if not ids_mon:
        return {}
    stmt = (
        select(MonAnNguyenLieu.idMonAn, NguyenLieu, MonAnNguyenLieu.laThanhPhanChinh)
        .join(MonAnNguyenLieu, MonAnNguyenLieu.idNguyenLieu == NguyenLieu.idNguyenLieu)
        .where(MonAnNguyenLieu.idMonAn.in_(ids_mon))
        .order_by(MonAnNguyenLieu.laThanhPhanChinh.desc(), NguyenLieu.tenNguyenLieu, NguyenLieu.idNguyenLieu)
    )
    theo_mon: dict[uuid.UUID, list[tuple[NguyenLieu, bool]]] = defaultdict(list)
    for id_mon, nguyen_lieu, chinh in db.execute(stmt):
        theo_mon[id_mon].append((nguyen_lieu, chinh))
    return theo_mon


def so_thich_of(db: Session, ids_mon: list[uuid.UUID]) -> dict[uuid.UUID, list[tuple[SoThich, float]]]:
    out: dict[uuid.UUID, list[tuple[SoThich, float]]] = defaultdict(list)
    if not ids_mon:
        return out
    stmt = (
        select(MonAnSoThich.idMonAn, SoThich, MonAnSoThich.trongSo)
        .join(SoThich, SoThich.idSoThich == MonAnSoThich.idSoThich)
        .where(MonAnSoThich.idMonAn.in_(ids_mon))
    )
    for id_mon, st, trong_so in db.execute(stmt).all():
        out[id_mon].append((st, float(trong_so)))
    return out


def mon_chua_nguyen_lieu(db: Session, ids_nguyen_lieu: list[uuid.UUID]) -> set[uuid.UUID]:
    if not ids_nguyen_lieu:
        return set()
    stmt = select(MonAnNguyenLieu.idMonAn).where(MonAnNguyenLieu.idNguyenLieu.in_(ids_nguyen_lieu)).distinct()
    return set(db.scalars(stmt).all())


def che_do_an_of(db: Session, ids_mon: list[uuid.UUID]) -> dict[uuid.UUID, set[uuid.UUID]]:
    out: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    if not ids_mon:
        return out
    stmt = select(MonAnCheDoAn.idMonAn, MonAnCheDoAn.idCheDoAn).where(MonAnCheDoAn.idMonAn.in_(ids_mon))
    for id_mon, id_cd in db.execute(stmt).all():
        out[id_mon].add(id_cd)
    return out


def diem_danh_gia_tb(db: Session, ids_mon: list[uuid.UUID]) -> dict[uuid.UUID, float]:
    if not ids_mon:
        return {}
    stmt = (
        select(DanhGia.idMonAn, func.avg(DanhGia.diemSo))
        .where(DanhGia.idMonAn.in_(ids_mon), DanhGia.trangThai == TrangThaiNoiDung.ACTIVE.value)
        .group_by(DanhGia.idMonAn)
    )
    return {r[0]: float(r[1]) for r in db.execute(stmt).all()}


def rating_quan_tb(db: Session, ids_mon: list[uuid.UUID]) -> dict[uuid.UUID, float]:
    """Rating Google trung bình của các quán bán món - thay cho đánh giá khi app chưa có review."""
    if not ids_mon:
        return {}
    stmt = (
        select(MonAnDiaDiem.idMonAn, func.avg(DiaDiem.diemTrungBinh))
        .join(DiaDiem, DiaDiem.idDiaDiem == MonAnDiaDiem.idDiaDiem)
        .where(MonAnDiaDiem.idMonAn.in_(ids_mon), DiaDiem.diemTrungBinh.is_not(None))
        .group_by(MonAnDiaDiem.idMonAn)
    )
    return {r[0]: float(r[1]) for r in db.execute(stmt).all()}


def yeu_thich_ids(db: Session, id_nguoi_dung: uuid.UUID) -> set[uuid.UUID]:
    stmt = select(DanhSachYeuThich.idMonAn).where(
        DanhSachYeuThich.idNguoiDung == id_nguoi_dung, DanhSachYeuThich.idMonAn.is_not(None)
    )
    return set(db.scalars(stmt).all())
