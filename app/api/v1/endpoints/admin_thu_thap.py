import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, status

from app.api.deps import DbSession, require_admin
from app.core.exceptions import ConflictError
from app.schemas.common import Message
from app.schemas.thu_thap import (
    DiaDiemAdminChiTietOut,
    KetQuaThuThapOut,
    MonAnAdminChiTietOut,
    TrangThaiThuThapOut,
    YeuCauThuThap,
)
from app.services import admin_thu_thap_service, dia_diem_service, mon_an_service, thu_thap_service

router = APIRouter(prefix="/admin/thu-thap", tags=["Admin - Thu thập dữ liệu"], dependencies=[Depends(require_admin)])


@router.post("", response_model=Message, status_code=status.HTTP_202_ACCEPTED)
def bat_dau_thu_thap(body: YeuCauThuThap, background_tasks: BackgroundTasks, db: DbSession):
    han_chot = admin_thu_thap_service.nhan_yeu_cau(db, body.loai, body.soMon)
    if han_chot is None:
        raise ConflictError("Đang có tiến trình thu thập chạy, thử lại sau khi xong", "THU_THAP_DANG_CHAY")
    background_tasks.add_task(admin_thu_thap_service.chay, body.loai, body.soMon, han_chot)
    return Message(message="Đã bắt đầu thu thập dữ liệu, xem tiến độ ở GET /admin/thu-thap/trang-thai")


@router.get("/trang-thai", response_model=TrangThaiThuThapOut)
def trang_thai_thu_thap(db: DbSession):
    return thu_thap_service.trang_thai(db)


@router.get("/ket-qua", response_model=KetQuaThuThapOut)
def ket_qua_thu_thap(db: DbSession):
    """Món/quán lần chạy gần nhất đã tạo mới hoặc cập nhật (xem được cả khi đang chạy)."""
    return thu_thap_service.ket_qua_chi_tiet(db)


@router.get("/mon-an/{id_mon}", response_model=MonAnAdminChiTietOut)
def chi_tiet_mon_an(id_mon: uuid.UUID, db: DbSession):
    return mon_an_service.get_chi_tiet_admin(db, id_mon)


@router.get("/dia-diem/{id_dia_diem}", response_model=DiaDiemAdminChiTietOut)
def chi_tiet_dia_diem(id_dia_diem: uuid.UUID, db: DbSession):
    return dia_diem_service.get_chi_tiet_admin(db, id_dia_diem)
