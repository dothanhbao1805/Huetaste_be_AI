import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationInfo, field_validator

from app.core.constants import LoaiThuThap
from app.schemas.mon_an import DiaDiemChiTietOut, MonAnChiTietOut


GIOI_HAN_MON_ADMIN = {LoaiThuThap.TAT_CA: 5, LoaiThuThap.MON_AN: 10}


class YeuCauThuThap(BaseModel):
    loai: LoaiThuThap = LoaiThuThap.TAT_CA
    soMon: int | None = Field(default=None, ge=1, le=10, validate_default=True)

    @field_validator("soMon", mode="before")
    @classmethod
    def _bo_qua_so_mon_khi_tim_quan(cls, so_mon: Any, info: ValidationInfo) -> Any:
        return None if info.data.get("loai") == LoaiThuThap.DIA_DIEM else so_mon

    @field_validator("soMon")
    @classmethod
    def _gioi_han_theo_loai(cls, so_mon: int | None, info: ValidationInfo) -> int | None:
        gioi_han = GIOI_HAN_MON_ADMIN.get(info.data.get("loai"))
        if gioi_han is None:
            return None
        if so_mon is not None and so_mon > gioi_han:
            raise ValueError(f"Lựa chọn này chỉ cho phép tối đa {gioi_han} món")
        return gioi_han if so_mon is None else so_mon


class LanThuThapOut(BaseModel):
    loai: LoaiThuThap
    soMon: int | None = None  # số món yêu cầu (đã áp mặc định); None khi chỉ thu thập địa điểm
    batDau: datetime
    ketThuc: datetime | None = None  # None khi đang chạy
    giaiDoan: Literal["thu_thap", "dinh_duong", "dich"] | None = None
    ketQua: dict[str, Any] | None = None  # kết quả từng bước và cờ lỗi như thu_thap_service.chay


class MonThuThapOut(BaseModel):
    idMonAn: uuid.UUID
    tenMon: str
    hinhAnh: str | None = None
    tenDanhMuc: str | None = None
    trangThai: str  # active | unverified | hidden
    moi: bool  # True: tạo mới trong lần chạy; False: món có sẵn được cập nhật/xác minh


class QuanThuThapOut(BaseModel):
    idDiaDiem: uuid.UUID
    tenDiaDiem: str
    diaChi: str | None = None
    anhUrl: str | None = None
    trangThai: str
    moi: bool


class KetQuaThuThapOut(BaseModel):
    """Món/quán lần chạy gần nhất đã tạo mới hoặc cập nhật (mới trước, rồi theo tên)."""

    monAn: list[MonThuThapOut] = []
    diaDiem: list[QuanThuThapOut] = []


class MonAnAdminChiTietOut(MonAnChiTietOut):
    """Chi tiết món cho admin: xem được cả món unverified/hidden mà API công khai ẩn."""

    trangThai: str


class DiaDiemAdminChiTietOut(DiaDiemChiTietOut):
    trangThai: str


class TrangThaiThuThapOut(BaseModel):
    dangChay: bool  # MySQL: theo khoá GET_LOCK nên thấy cả worker/CLI ở tiến trình khác
    lanCuoi: LanThuThapOut | None = None  # lần chạy gần nhất trong tiến trình API này
