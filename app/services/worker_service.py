"""Giới hạn từng lượt tự động kể cả khi một dịch vụ ngoài treo."""

import logging
import multiprocessing
import time

from app.core.constants import LoaiThuThap
from app.core.han_thu_thap import han_tac_vu
from app.db.session import SessionLocal
from app.services import dich_mon_an_service, dinh_duong_service, rag_service, thu_thap_service

logger = logging.getLogger(__name__)
_TOI_DA_GIAY = 10 * 60
_GIAY_DON_DEP = 1.0


def _chay_tac_vu(loai: LoaiThuThap | None, han_chot: float) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if time.monotonic() >= han_chot:
        return
    if loai is not None:
        thu_thap_service.chay(loai, han_chot_tuyet_doi=han_chot)
        return

    token = han_tac_vu.set(han_chot)
    try:
        dinh_duong_service.chay(han_chot=han_chot)
    finally:
        han_tac_vu.reset(token)


def _gioi_han_luot(loai: LoaiThuThap | None) -> None:
    han_chot = time.monotonic() + _TOI_DA_GIAY
    han_xu_ly = han_chot - _GIAY_DON_DEP
    ten = loai.value if loai is not None else "dinh_duong"
    tien_trinh = multiprocessing.get_context("spawn").Process(
        target=_chay_tac_vu, args=(loai, han_xu_ly), daemon=True,
    )
    try:
        tien_trinh.start()
        tien_trinh.join(timeout=max(0, han_xu_ly - time.monotonic()))
        if tien_trinh.is_alive():
            logger.warning("Tác vụ tự động %s hết 10 phút, dừng lượt này", ten)
        elif tien_trinh.exitcode != 0:
            raise RuntimeError(f"Tác vụ tự động {ten} thoát với mã {tien_trinh.exitcode}")
    finally:
        if tien_trinh.pid is not None and tien_trinh.is_alive():
            tien_trinh.kill()
            tien_trinh.join(timeout=max(0, han_chot - time.monotonic()))
        if not tien_trinh.is_alive():
            tien_trinh.close()


def thu_thap(loai: LoaiThuThap) -> None:
    _gioi_han_luot(loai)


def bo_sung_dinh_duong() -> None:
    _gioi_han_luot(None)


def dich_mon_an() -> None:
    # Worker tổng hợp và worker chỉ dịch có thể chạy ở hai tiến trình khác nhau.
    with SessionLocal() as db, thu_thap_service.khoa_thu_thap(db, "huetaste_dich_mon_an") as co_khoa:
        if not co_khoa:
            logger.info("Đang có worker khác dịch món ăn, bỏ qua lượt này")
            return
        logger.info("Dịch món ăn: %s", dich_mon_an_service.chay())


def lap_chi_muc_rag() -> None:
    with SessionLocal() as db, thu_thap_service.khoa_thu_thap(db, "huetaste_rag") as co_khoa:
        if not co_khoa:
            logger.info("Đang có worker khác đồng bộ chỉ mục RAG, bỏ qua lượt này")
            return
        logger.info("Đồng bộ chỉ mục RAG: %s", rag_service.dong_bo(db))
