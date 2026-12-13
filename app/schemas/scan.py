import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.schemas.mon_an import MonAnChiTietOut, MonAnOut


class TrangThaiScan(StrEnum):
    CO_TRONG_HE_THONG = "CO_TRONG_HE_THONG"  # món active -> có monAn (trang chi tiết)
    DANG_CAP_NHAT = "DANG_CAP_NHAT"  # món Huế mới, đang tìm hiểu nền -> app gọi lại GET /scan/{id}
    CHUA_XAC_MINH = "CHUA_XAC_MINH"  # đã tìm hiểu nhưng không xác minh được -> chỉ thông tin cơ bản
    KHONG_LUU = "KHONG_LUU"  # không phải món đặc trưng Huế -> không lưu DB


class ScanOut(BaseModel):
    idLichSuScan: uuid.UUID
    trangThai: TrangThaiScan
    duongDanAnh: str
    tenMonNhanDien: str
    doTinCay: float | None = Field(default=None, description="Model tự đánh giá 0..1, chỉ tham khảo")
    moTaNgan: str | None = None
    laMonDacTrungHue: bool
    idMonAn: uuid.UUID | None = None
    monAn: MonAnChiTietOut | None = None
    monTuongTu: list[MonAnOut] = []


class LocLichSuScan(StrEnum):
    TAT_CA = "tat_ca"
    DAC_SAN = "dac_san"  # món đặc trưng Huế
    DANG_CAP_NHAT = "dang_cap_nhat"  # món Huế chưa vào danh mục chính thức (DANG_CAP_NHAT hoặc CHUA_XAC_MINH)
    DA_LUU = "da_luu"  # món nằm trong yêu thích


class LichSuScanOut(BaseModel):
    idLichSuScan: uuid.UUID
    trangThai: TrangThaiScan
    duongDanAnh: str
    tenMonNhanDien: str | None = None
    doTinCay: float | None = None
    moTaNgan: str | None = None
    laMonDacTrungHue: bool
    daLuu: bool
    idMonAn: uuid.UUID | None = None
    ngayTao: datetime


class MonScanKhongLuuOut(BaseModel):
    tenMon: str
    soLanScan: int
    soNguoiScan: int
    lanCuoi: datetime


class BoQuaMonScan(BaseModel):
    """Admin ẩn món khỏi danh sách scan không lưu (`boQua=False` để hiện lại)."""

    tenMon: str = Field(min_length=1, max_length=255)
    boQua: bool = True


class ThemMonScan(BaseModel):
    tenMon: str = Field(min_length=1, max_length=255)


class MonScanDaThemOut(BaseModel):
    idMonAn: uuid.UUID
    tenMon: str
    trangThai: str  # thường là unverified; chuyển active khi tìm hiểu nền xác minh được
    daTonTai: bool  # True: món đã có sẵn trong DB, không tạo mới
    soLuotScanDaGan: int
