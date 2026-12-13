import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.schemas.common import Message, Page
from app.schemas.thong_bao import SoChuaDocOut, ThongBaoOut
from app.services import thong_bao_service

router = APIRouter(prefix="/users/me/thong-bao", tags=["Thông báo"])


@router.get("", response_model=Page[ThongBaoOut])
def list_thong_bao(
    user: CurrentUser,
    db: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    """Mới nhất trước; tạo luôn các thông báo theo giờ đã đến hạn (nhắc bữa ăn, ngày rằm, thời tiết)."""
    return thong_bao_service.list_cua_toi(db, user, page, size)


@router.get("/chua-doc", response_model=SoChuaDocOut)
def so_chua_doc(user: CurrentUser, db: DbSession):
    return thong_bao_service.so_chua_doc(db, user)


@router.post("/da-doc-tat-ca", response_model=Message)
def doc_tat_ca(user: CurrentUser, db: DbSession):
    thong_bao_service.doc_tat_ca(db, user)
    return Message(message="Đã đánh dấu tất cả là đã đọc")


@router.post("/{id_thong_bao}/da-doc", response_model=Message)
def danh_dau_da_doc(id_thong_bao: uuid.UUID, user: CurrentUser, db: DbSession):
    thong_bao_service.danh_dau_da_doc(db, user, id_thong_bao)
    return Message(message="Đã đọc")
