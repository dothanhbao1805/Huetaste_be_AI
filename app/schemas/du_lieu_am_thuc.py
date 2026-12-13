from uuid import UUID

from pydantic import BaseModel

from app.core.constants import TrangThaiNoiDung


class MonAnAdminOut(BaseModel):
    idMonAn: UUID
    tenMon: str
    hinhAnh: str | None
    tenDanhMuc: str | None
    trangThai: TrangThaiNoiDung


class DiaDiemAdminOut(BaseModel):
    idDiaDiem: UUID
    tenDiaDiem: str
    diaChi: str | None
    anhUrl: str | None
    trangThai: TrangThaiNoiDung
