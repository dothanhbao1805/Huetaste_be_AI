import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.api.deps import ContentLanguage, DbSession, OptionalUser
from app.schemas.common import Page
from app.schemas.danh_gia import TrangDanhGiaOut
from app.schemas.mon_an import MonAnChiTietOut, MonAnTimKiemOut
from app.services import danh_gia_service, mon_an_service

router = APIRouter(prefix="/mon-an", tags=["Món ăn"])


@router.get("", response_model=Page[MonAnTimKiemOut])
def search_mon_an(
    db: DbSession,
    ngon_ngu: ContentLanguage,
    q: Annotated[str | None, Query(description="Tên món, gõ có hoặc không dấu")] = None,
    idDanhMucMonAn: uuid.UUID | None = None,
    nguyenLieu: Annotated[
        list[str] | None, Query(description="Tên nguyên liệu, lặp lại để lọc món có đủ tất cả")
    ] = None,
    sapXep: Annotated[
        Literal["ten", "pho_bien", "gia_thap"], Query(description="ten | pho_bien (nhiều quán bán) | gia_thap")
    ] = "ten",
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    return mon_an_service.search(
        db,
        q=q,
        id_danh_muc=idDanhMucMonAn,
        nguyen_lieu=nguyenLieu or [],
        sap_xep=sapXep,
        page=page,
        size=size,
        ngon_ngu=ngon_ngu,
    )


@router.get("/{id_mon_an}", response_model=MonAnChiTietOut)
def get_mon_an(id_mon_an: uuid.UUID, db: DbSession, user: OptionalUser, ngon_ngu: ContentLanguage):
    return mon_an_service.get_chi_tiet(db, id_mon_an, user, ngon_ngu=ngon_ngu)


@router.get("/{id_mon_an}/danh-gia", response_model=TrangDanhGiaOut)
def list_danh_gia(
    id_mon_an: uuid.UUID,
    db: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    return danh_gia_service.list_mon(db, id_mon_an, page, size)
