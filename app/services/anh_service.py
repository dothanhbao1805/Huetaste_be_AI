"""App báo ảnh không tải được. Server tự tải thử lại rồi mới xoá, không tin lời báo của client."""
import logging

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.repositories import anh_repo
from app.services import kiem_tra_anh_service

logger = logging.getLogger(__name__)

_CHO_TOI_DA_GIAY = 180.0
# shortcut: chỉ chống kiểm tra trùng trong 1 tiến trình; chạy nhiều tiến trình thì cần khoá chung
_dang_kiem_tra: set[str] = set()


def bao_hong(db: Session, url: str, background_tasks: BackgroundTasks) -> None:
    # chỉ tải URL https đang có trong DB: chặn SSRF, và không đụng ảnh upload (/uploads, http khi dev)
    if url.startswith("https://") and url not in _dang_kiem_tra and anh_repo.dang_dung(db, url):
        _dang_kiem_tra.add(url)
        background_tasks.add_task(xoa_neu_hong, url)


def xoa_neu_hong(url: str) -> None:
    """Chạy nền. Lỗi kết nối, 429, 5xx chưa kết luận được nên giữ ảnh (server có thể đang mất mạng)."""
    try:
        ket_qua = kiem_tra_anh_service.kiem_tra(
            url, timeout=_CHO_TOI_DA_GIAY, khi_qua_han=kiem_tra_anh_service.HONG
        )
        if ket_qua != kiem_tra_anh_service.HONG:
            return
        with SessionLocal() as db:
            anh_repo.go_url(db, url)
            db.commit()
        logger.info("Đã xoá ảnh hỏng: %s", url)
    except Exception:
        logger.exception("Lỗi khi xử lý ảnh báo hỏng: %s", url)
    finally:
        _dang_kiem_tra.discard(url)
