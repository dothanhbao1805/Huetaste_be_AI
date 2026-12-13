import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.mon_an import DiaDiemOut, MonAnOut


class CuocTroChuyenOut(BaseModel):
    idCuocTroChuyen: uuid.UUID
    tieuDe: str | None = None
    ngayTao: datetime


class TinNhanOut(BaseModel):
    """`loaiNoiDung="goi_y"`: kèm `monAn` hoặc `diaDiem` để app vẽ thẻ; `noiDung` là lý do giải thích."""

    idTinNhan: uuid.UUID
    nguoiGui: str = Field(description="NGUOI_DUNG | TRO_LY")
    loaiNoiDung: str = Field(description="text | goi_y")
    noiDung: str
    ngayTao: datetime
    idGoiY: uuid.UUID | None = None
    diemSo: float | None = Field(default=None, description="0..1 (chỉ tin goi_y)")
    monAn: MonAnOut | None = None
    diaDiem: DiaDiemOut | None = None


class GuiTinNhan(BaseModel):
    noiDung: str = Field(min_length=1, max_length=1000)
    viDo: float | None = Field(default=None, ge=-90, le=90)
    kinhDo: float | None = Field(default=None, ge=-180, le=180)


class TheMonOut(BaseModel):
    """Thẻ món trong câu trả lời; `idGoiY` null khi món đến từ tìm kiếm/chi tiết (không phải gợi ý)."""

    idGoiY: uuid.UUID | None = None
    monAn: MonAnOut
    diemSo: float | None = None
    lyDoGiaiThich: str | None = None


class TheDiaDiemOut(BaseModel):
    idGoiY: uuid.UUID | None = None
    diaDiem: DiaDiemOut
    diemSo: float | None = None
    lyDoGiaiThich: str | None = None


class TraLoiOut(BaseModel):
    tinNhanNguoiDung: TinNhanOut
    traLoi: TinNhanOut
    monAn: list[TheMonOut] = []
    diaDiem: list[TheDiaDiemOut] = []
