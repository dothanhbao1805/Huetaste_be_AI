from fastapi import APIRouter, BackgroundTasks, status
from pydantic import BaseModel, Field

from app.api.deps import DbSession
from app.schemas.common import Message
from app.services import anh_service

router = APIRouter(prefix="/anh", tags=["Ảnh"])


class BaoAnhHong(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


@router.post("/bao-hong", response_model=Message, status_code=status.HTTP_202_ACCEPTED)
def bao_hong(body: BaoAnhHong, db: DbSession, background_tasks: BackgroundTasks):
    """Công khai vì khách cũng xem được món/quán."""
    anh_service.bao_hong(db, body.url, background_tasks)
    return Message(message="Đã ghi nhận")
