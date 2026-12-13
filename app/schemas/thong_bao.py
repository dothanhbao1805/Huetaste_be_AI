import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.constants import LoaiThongBao


class ThongBaoOut(BaseModel):
    """`idMonAn`/`idDiaDiem`/`idBaoCao`: nơi app mở khi người dùng bấm vào thông báo."""

    model_config = ConfigDict(from_attributes=True)

    idThongBao: uuid.UUID
    loai: LoaiThongBao
    tieuDe: str
    noiDung: str
    idMonAn: uuid.UUID | None = None
    idDiaDiem: uuid.UUID | None = None
    idBaoCao: uuid.UUID | None = None
    daDoc: bool
    ngayTao: datetime


class SoChuaDocOut(BaseModel):
    soChuaDoc: int = Field(ge=0)
