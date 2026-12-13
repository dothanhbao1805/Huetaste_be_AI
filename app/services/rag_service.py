"""Lập chỉ mục catalog công khai và xếp hạng ứng viên cho chatbot."""

import hashlib
import logging
import uuid
from collections.abc import Collection
from dataclasses import dataclass
from decimal import Decimal
from operator import mul
from urllib.parse import urlsplit

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import ExternalServiceError
from app.core.geo import khu_vuc
from app.repositories import mon_an_repo, rag_repo
from app.repositories.rag_repo import LoaiTaiLieu
from app.services import embedding_service

logger = logging.getLogger(__name__)
_CO_LO = 24


@dataclass(frozen=True)
class TaiLieu:
    id_noi_dung: uuid.UUID
    tieu_de: str
    van_ban: str
    nguon: str | None = None

    @property
    def ma_bam(self) -> str:
        return hashlib.sha256(self.van_ban.encode("utf-8")).hexdigest()


def _nguon_http(url: str | None) -> str | None:
    url = (url or "").strip()
    if not url or len(url) > 500 or any(c.isspace() for c in url):
        return None
    try:
        link = urlsplit(url)
        if link.scheme in {"https", "http"} and link.hostname and link.username is None:
            return url
    except ValueError:
        pass
    return None


def _van_ban(fields: dict[str, str | None]) -> str:
    return "\n".join(f"{ten}: {gia_tri}" for ten, gia_tri in fields.items() if gia_tri)


def _khu_vuc_quan(vi_do: Decimal | None, kinh_do: Decimal | None) -> str | None:
    if vi_do is None or kinh_do is None:
        return None
    ten = {"co_do": "Kinh thành và Gia Hội", "bo_bac": "Bờ bắc sông Hương", "bo_nam": "Bờ nam sông Hương"}
    ma = khu_vuc(float(vi_do), float(kinh_do))
    return ten[ma] if ma else None


def _tai_lieu(
    db: Session, loai: LoaiTaiLieu, *, sau_id: uuid.UUID | None = None,
    ids: Collection[uuid.UUID] | None = None,
) -> list[TaiLieu]:
    size = len(ids) if ids is not None else _CO_LO
    if loai == "dia_diem":
        quan = rag_repo.list_quan(db, sau_id=sau_id, size=size, ids=ids)
        thuc_don = rag_repo.ten_mon_theo_quan(db, [dd.idDiaDiem for dd in quan])
        return [
            TaiLieu(
                dd.idDiaDiem, dd.tenDiaDiem,
                _van_ban({
                    "Quán ăn tại Huế": dd.tenDiaDiem,
                    "Khu vực": _khu_vuc_quan(dd.viDo, dd.kinhDo),
                    "Địa chỉ": (dd.diaChi or "")[:250],
                    "Món đang bán": ", ".join(thuc_don.get(dd.idDiaDiem, []))[:750],
                }),
            )
            for dd in quan
        ]

    mon = rag_repo.list_mon(db, sau_id=sau_id, size=size, ids=ids)
    ids_mon = [m.idMonAn for m, _ in mon]
    nguyen_lieu = mon_an_repo.nguyen_lieu_theo_mon(db, ids_mon)
    tags = mon_an_repo.so_thich_of(db, ids_mon)
    return [
        TaiLieu(
            m.idMonAn, m.tenMon,
            _van_ban({
                "Món ăn Huế": m.tenMon,
                "Tên tiếng Anh": m.tenHienThiEn,
                "Danh mục": danh_muc,
                "Nguyên liệu": ", ".join(n.tenNguyenLieu for n, _ in nguyen_lieu.get(m.idMonAn, []))[:400],
                "Hương vị và kiểu món": ", ".join(sorted(t.tenSoThich for t, _ in tags.get(m.idMonAn, [])))[:300],
                "Mô tả": (m.moTa or "")[:1000],
            }),
            _nguon_http(m.nguonThamKhao),
        )
        for m, danh_muc in mon
    ]


def kien_thuc_mon(db: Session, ids: list[uuid.UUID]) -> list[TaiLieu]:
    if not ids:
        return []
    theo_id = {t.id_noi_dung: t for t in _tai_lieu(db, "mon_an", ids=ids)}
    return [theo_id[id_] for id_ in ids if id_ in theo_id]


def dong_bo(db: Session) -> dict[str, int]:
    """Gọi embedding theo lô và commit từng lô để lần chạy sau tiếp tục được."""
    thong_ke = {"da_luu": 0, "khong_doi": 0, "thay_doi_khi_dong_bo": 0}
    model = embedding_service.PHIEN_BAN
    rag_repo.xoa_khong_active(db)
    db.commit()
    for loai in ("mon_an", "dia_diem"):
        sau_id = None
        while lo := _tai_lieu(db, loai, sau_id=sau_id):
            sau_id = lo[-1].id_noi_dung
            da_luu = rag_repo.ban_ghi(db, loai, [t.id_noi_dung for t in lo])
            can_luu = []
            for t in lo:
                cu = da_luu.get(t.id_noi_dung)
                if cu is not None and cu.model == model and cu.maBam == t.ma_bam:
                    thong_ke["khong_doi"] += 1
                else:
                    can_luu.append(t)
            db.commit()
            if not can_luu:
                continue

            vectors = embedding_service.tai_lieu([t.van_ban for t in can_luu])
            ids = [t.id_noi_dung for t in can_luu]
            # Kiểm tra lại sau I/O để không ghi vector lỗi thời nếu catalog vừa đổi.
            moi = {t.id_noi_dung: t.ma_bam for t in _tai_lieu(db, loai, ids=ids)}
            for t, vector in zip(can_luu, vectors, strict=True):
                if moi.get(t.id_noi_dung) != t.ma_bam:
                    thong_ke["thay_doi_khi_dong_bo"] += 1
                    continue
                rag_repo.luu(
                    db, loai, t.id_noi_dung, da_luu.get(t.id_noi_dung),
                    ma_bam=t.ma_bam, model=model, vector=vector,
                )
                thong_ke["da_luu"] += 1
            db.commit()
    return thong_ke


def tim(
    db: Session, loai: LoaiTaiLieu, truy_van: str, size: int, *,
    ids: Collection[uuid.UUID] | None = None,
) -> list[uuid.UUID]:
    truy_van = truy_van.strip()[:300]
    if not (settings.RAG_BAT and settings.GEMINI_API_KEY and truy_van and size > 0) or (ids is not None and not ids):
        return []
    ung_vien = rag_repo.list_vector(db, loai, embedding_service.PHIEN_BAN, ids)
    if not ung_vien:
        return []
    try:
        vector_truy_van = embedding_service.truy_van(truy_van)
    except ExternalServiceError as exc:
        logger.warning("RAG bỏ qua truy xuất vector: %s", exc.code)
        return []

    dinh_dang = embedding_service.DINH_DANG_VECTOR
    xep_hang = []
    for id_, vector in ung_vien:
        if len(vector) != dinh_dang.size:
            continue
        diem = sum(map(mul, vector_truy_van, dinh_dang.unpack(vector)))
        if diem >= settings.RAG_NGUONG_DIEM:
            xep_hang.append((-diem, id_))
    return [id_ for _, id_ in sorted(xep_hang)[:size]]
