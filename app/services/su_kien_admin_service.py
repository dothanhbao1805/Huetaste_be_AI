import asyncio
import json
from collections.abc import AsyncIterator
from time import monotonic

from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import sessionmaker

from app.api.deps import get_current_user, require_admin
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.repositories import su_kien_admin_repo

CHU_KY_DOC = 1
CHU_KY_HEARTBEAT = 15


def _doc(
    tao_phien: sessionmaker,
    creds: HTTPAuthorizationCredentials,
    moc: int | None,
) -> tuple[int, list[tuple[int, str, str]]]:
    # Giải phóng kết nối DB giữa các lần đọc, kể cả khi trình duyệt mở cả ngày.
    with tao_phien() as db:
        require_admin(get_current_user(db, creds))
        hien_tai = su_kien_admin_repo.moc_hien_tai(db)
        if moc is None or moc < hien_tai - su_kien_admin_repo.SO_SU_KIEN_LUU or moc > hien_tai:
            return hien_tai, []
        return moc, [
            (su_kien.idSuKienAdmin, su_kien.loai, str(su_kien.idBaoCao))
            for su_kien in su_kien_admin_repo.doc_sau(db, moc)
        ]


def _frame(moc: int, loai: str, data: dict) -> str:
    return f"id: {moc}\nevent: {loai}\ndata: {json.dumps(data)}\n\n"


async def stream(
    tao_phien: sessionmaker,
    creds: HTTPAuthorizationCredentials,
    moc: int | None,
) -> AsyncIterator[str]:
    vua_mo = True
    lan_gui = monotonic()
    while True:
        try:
            moc_moi, su_kien = await run_in_threadpool(_doc, tao_phien, creds, moc)
        except (UnauthorizedError, ForbiddenError):
            return

        if vua_mo or moc_moi != moc:
            moc = moc_moi
            vua_mo = False
            yield _frame(moc, "dong_bo", {})
            lan_gui = monotonic()

        for moc, loai, id_bao_cao in su_kien:
            yield _frame(moc, loai, {"idBaoCao": id_bao_cao})
            lan_gui = monotonic()

        if su_kien:
            continue
        if monotonic() - lan_gui >= CHU_KY_HEARTBEAT:
            yield ": heartbeat\n\n"
            lan_gui = monotonic()
        await asyncio.sleep(CHU_KY_DOC)
