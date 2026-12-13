"""Giám sát tiến trình thu thập admin với một hạn chót cho toàn bộ lượt."""

import logging
import multiprocessing
import time
from datetime import datetime
from multiprocessing.connection import Connection
from threading import Lock
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.constants import LoaiThuThap
from app.services import thu_thap_service

logger = logging.getLogger(__name__)
_khoa_nhan_yeu_cau = Lock()
_GIAY_DON_DEP = 1.0


def nhan_yeu_cau(db: Session, loai: LoaiThuThap, so_mon: int | None) -> float | None:
    with _khoa_nhan_yeu_cau:
        if thu_thap_service.dang_chay(db):
            return None
        thu_thap_service._lan_cuoi = {
            "loai": loai, "soMon": so_mon, "batDau": datetime.now(), "ketThuc": None,
            "giaiDoan": "thu_thap", "ketQua": None, "ghi": {"monAn": {}, "diaDiem": {}},
        }
        return time.monotonic() + min(5, max(1, settings.THU_THAP_TOI_DA_PHUT)) * 60


def _chay_tien_trinh(loai: LoaiThuThap, so_mon: int | None, han_chot: float, gui: Connection) -> None:
    with gui:
        ket_qua = thu_thap_service.chay(
            loai, so_mon, han_chot_tuyet_doi=han_chot,
            tra_dinh_duong_mon_moi=True, bao_trang_thai=lambda du_lieu: gui.send((False, du_lieu)),
        )
        if ket_qua is None:
            gui.send((True, {"ketQua": {"loi": "Đang có tiến trình thu thập khác chạy"}}))
        else:
            gui.send((True, thu_thap_service._lan_cuoi))


def chay(loai: LoaiThuThap, so_mon: int | None, han_chot: float) -> None:
    """Tách tiến trình để có thể ngắt cả lời gọi I/O đang chờ khi hết giờ."""
    ctx = multiprocessing.get_context("spawn")
    nhan, gui = ctx.Pipe(duplex=False)
    han_xu_ly = han_chot - _GIAY_DON_DEP
    tien_trinh = ctx.Process(target=_chay_tien_trinh, args=(loai, so_mon, han_xu_ly, gui), daemon=True)
    lan = dict(thu_thap_service._lan_cuoi or {})
    xong = False
    loi: str | None = None
    try:
        if time.monotonic() < han_xu_ly:
            tien_trinh.start()
            gui.close()
            while nhan.poll(max(0, han_xu_ly - time.monotonic())):
                xong, tien_do = nhan.recv()
                bat_dau = lan["batDau"]
                lan.update(tien_do, batDau=bat_dau, ketThuc=None)
                thu_thap_service._lan_cuoi = dict(lan)
                if xong or time.monotonic() >= han_xu_ly:
                    break
    except EOFError:
        if time.monotonic() < han_xu_ly:
            loi = "Tiến trình thu thập kết thúc giữa chừng"
    except Exception:
        logger.exception("Không giám sát được tiến trình thu thập admin")
        loi = "Tiến trình thu thập gặp lỗi"
    finally:
        if tien_trinh.pid is not None:
            if tien_trinh.is_alive() and not xong:
                tien_trinh.kill()
            tien_trinh.join(timeout=max(0, han_chot - time.monotonic()))
            if tien_trinh.is_alive():
                tien_trinh.kill()
            else:
                tien_trinh.close()
        nhan.close()
        gui.close()
        ket_qua: dict[str, Any] = dict(lan.get("ketQua") or {})
        if not xong:
            if loi:
                ket_qua["loi"] = loi
            else:
                ket_qua["hetGio"] = True
        thu_thap_service._lan_cuoi = {**lan, "giaiDoan": None, "ketThuc": datetime.now(), "ketQua": ket_qua}
