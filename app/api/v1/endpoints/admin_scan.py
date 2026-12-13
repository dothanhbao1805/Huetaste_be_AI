from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status

from app.api.deps import DbSession, require_admin
from app.schemas.common import Message
from app.schemas.scan import BoQuaMonScan, MonScanDaThemOut, MonScanKhongLuuOut, ThemMonScan
from app.services import scan_service

router = APIRouter(prefix="/admin/scan", tags=["Admin - Scan"], dependencies=[Depends(require_admin)])


@router.get("/mon-khong-luu", response_model=list[MonScanKhongLuuOut])
def mon_khong_luu(
    db: DbSession,
    daBoQua: Annotated[bool, Query(description="True: xem các món admin đã bỏ qua")] = False,
):
    """Món người dùng hay scan nhưng không phải đặc trưng Huế nên không lưu vào MonAn."""
    return scan_service.list_mon_khong_luu(db, daBoQua)


@router.put("/mon-khong-luu/bo-qua", response_model=Message)
def bo_qua_mon_scan(body: BoQuaMonScan, db: DbSession):
    """Ẩn món khỏi danh sách (hoặc hiện lại khi `boQua=false`)."""
    so_luot = scan_service.dat_bo_qua(db, body.tenMon, body.boQua)
    return Message(message=f"Đã {'bỏ qua' if body.boQua else 'khôi phục'} {so_luot} lượt scan")


@router.post("/mon-khong-luu/them", response_model=MonScanDaThemOut, status_code=status.HTTP_201_CREATED)
def them_mon_scan(body: ThemMonScan, background_tasks: BackgroundTasks, db: DbSession):
    """Thêm món vào MonAn (unverified) rồi tìm hiểu nền như món Huế mới từ scan."""
    mon, da_ton_tai, so_luot = scan_service.them_vao_he_thong(db, body.tenMon, background_tasks)
    return MonScanDaThemOut(
        idMonAn=mon.idMonAn,
        tenMon=mon.tenMon,
        trangThai=mon.trangThai,
        daTonTai=da_ton_tai,
        soLuotScanDaGan=so_luot,
    )
