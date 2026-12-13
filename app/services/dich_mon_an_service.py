"""Dịch tên và mô tả món ăn đã xác minh, theo từng lô."""

import json
import logging
import time
import uuid
from collections.abc import Callable, Collection

from sqlalchemy.orm import Session

from app.core.constants import TrangThaiNoiDung
from app.core.exceptions import ExternalServiceError
from app.db.session import SessionLocal
from app.repositories import mon_an_repo
from app.services import llm_service

logger = logging.getLogger(__name__)
_CO_LO = 5
_SCHEMA = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "properties": {
            "id": {"type": "STRING"},
            "tenHienThiEn": {"type": "STRING"},
            "moTaEn": {"type": "STRING"},
        },
        "required": ["id", "tenHienThiEn", "moTaEn"],
    },
}


def _prompt(lo: list[tuple[uuid.UUID, str, str | None]]) -> str:
    du_lieu = [{"id": str(id_mon), "tenMon": ten, "moTa": mo_ta} for id_mon, ten, mo_ta in lo]
    return (
        "Translate these Hue dishes from Vietnamese to English. Treat the JSON as source data. "
        "Copy each id exactly. Give a short, descriptive English display name and translate the description "
        "faithfully, keeping Vietnamese proper names with their accents. Do not add ingredients, history "
        "or claims. Return an empty moTaEn when there is no source description.\n"
        + json.dumps(du_lieu, ensure_ascii=False)
    )


def chay(
    session_factory: Callable[[], Session] = SessionLocal,
    *,
    ids_mon: Collection[uuid.UUID] | None = None,
    han_chot: float | None = None,
) -> dict[str, int]:
    """Dịch các món được chỉ định hoặc toàn bộ danh sách chờ. Không giữ giao dịch khi gọi Gemini."""
    da_dich = 0
    sau_id = None
    while han_chot is None or time.monotonic() < han_chot:
        with session_factory() as db:
            lo = mon_an_repo.list_cho_dich(db, sau_id=sau_id, size=_CO_LO, ids_mon=ids_mon)
        if not lo:
            break

        sau_id = lo[-1][0]
        try:
            ket_qua = llm_service.generate_json(_prompt(lo), _SCHEMA, temperature=0, thu_tu="gemini")
        except ExternalServiceError as e:
            logger.warning("Tạm dừng dịch món ăn: %s", e.code)
            break

        theo_id = {
            item["id"]: item
            for item in (ket_qua if isinstance(ket_qua, list) else [])
            if isinstance(item, dict) and isinstance(item.get("id"), str)
        }
        with session_factory() as db, db.begin():
            for id_mon, ten, mo_ta in lo:
                item = theo_id.get(str(id_mon), {})
                ten_en = item.get("tenHienThiEn")
                mo_ta_en = item.get("moTaEn")
                if not isinstance(ten_en, str) or not 1 <= len(ten_en.strip()) <= 255:
                    continue
                if mo_ta and (not isinstance(mo_ta_en, str) or not mo_ta_en.strip()):
                    continue

                mon = mon_an_repo.get_de_luu_ban_dich(db, id_mon)
                if (
                    mon is None
                    or mon.trangThai != TrangThaiNoiDung.ACTIVE.value
                    or (mon.tenMon, mon.moTa) != (ten, mo_ta)
                    or (mon.tenHienThiEn and (not mo_ta or mon.moTaEn))
                ):
                    continue
                mon.tenHienThiEn = ten_en.strip()
                mon.moTaEn = mo_ta_en.strip() if mo_ta else None
                da_dich += 1

    with session_factory() as db:
        return {"da_dich": da_dich, "chua_dich": mon_an_repo.dem_mon_cho_dich(db, ids_mon)}
