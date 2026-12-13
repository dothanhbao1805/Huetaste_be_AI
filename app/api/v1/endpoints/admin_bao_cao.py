import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import sessionmaker

from app.api.deps import DbSession, bearer, require_admin
from app.core.constants import TrangThaiBaoCao
from app.repositories import bao_cao_repo
from app.schemas.bao_cao import BaoCaoOut, SoBaoCaoChoXuLyOut, XuLyBaoCao
from app.schemas.common import Page
from app.services import bao_cao_service, su_kien_admin_service

router = APIRouter(prefix="/admin/bao-cao", tags=["Admin - Báo cáo"], dependencies=[Depends(require_admin)])


@router.get("", response_model=Page[BaoCaoOut])
def list_bao_cao(
    db: DbSession,
    trangThai: TrangThaiBaoCao | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    return bao_cao_service.list_admin(db, trangThai.value if trangThai else None, page, size)


@router.get("/cho-xu-ly", response_model=SoBaoCaoChoXuLyOut)
def so_bao_cao_cho_xu_ly(db: DbSession):
    return SoBaoCaoChoXuLyOut(soChoXuLy=bao_cao_repo.dem_cho_xu_ly(db))


@router.get("/su-kien", response_class=StreamingResponse)
def stream_bao_cao(
    db: DbSession,
    creds: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
    sau: Annotated[int | None, Query(ge=0, le=2**63 - 1)] = None,
):
    tao_phien = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    return StreamingResponse(
        su_kien_admin_service.stream(tao_phien, creds, sau),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
    )


@router.get("/{id_bao_cao}", response_model=BaoCaoOut)
def get_bao_cao(id_bao_cao: uuid.UUID, db: DbSession):
    return bao_cao_service.get_admin(db, id_bao_cao)


@router.post("/{id_bao_cao}/xu-ly", response_model=BaoCaoOut)
def xu_ly_bao_cao(id_bao_cao: uuid.UUID, body: XuLyBaoCao, db: DbSession):
    return bao_cao_service.xu_ly(db, id_bao_cao, body)
