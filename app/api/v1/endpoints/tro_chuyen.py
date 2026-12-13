import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.common import Message, Page
from app.schemas.tro_chuyen import CuocTroChuyenOut, GuiTinNhan, TinNhanOut, TraLoiOut
from app.services import tro_chuyen_service

router = APIRouter(prefix="/tro-chuyen", tags=["Trợ lý ảo"])


@router.post("", response_model=CuocTroChuyenOut, status_code=status.HTTP_201_CREATED)
def tao_cuoc(user: CurrentUser, db: DbSession):
    return tro_chuyen_service.tao_cuoc(db, user)


@router.get("", response_model=Page[CuocTroChuyenOut])
def list_cuoc(
    user: CurrentUser,
    db: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    return tro_chuyen_service.list_cuoc(db, user, page, size)


@router.get("/{id_cuoc}/tin-nhan", response_model=Page[TinNhanOut])
def list_tin_nhan(
    id_cuoc: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 50,
):
    return tro_chuyen_service.list_tin_nhan(db, user, id_cuoc, page, size)


@router.post("/{id_cuoc}/tin-nhan", response_model=TraLoiOut)
def gui_tin_nhan(id_cuoc: uuid.UUID, body: GuiTinNhan, user: CurrentUser, db: DbSession):
    """Gửi câu hỏi; trợ lý ảo trả lời kèm thẻ món/quán lấy từ DB. Gemini chậm ~3-8s nên app nên hiện loading."""
    return tro_chuyen_service.gui_tin_nhan(db, user, id_cuoc, body)


@router.delete("/{id_cuoc}", response_model=Message)
def xoa_cuoc(id_cuoc: uuid.UUID, user: CurrentUser, db: DbSession):
    tro_chuyen_service.xoa_cuoc(db, user, id_cuoc)
    return Message(message="Đã xóa cuộc trò chuyện")
