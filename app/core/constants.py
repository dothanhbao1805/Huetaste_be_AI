from enum import StrEnum


class VaiTro(StrEnum):
    USER = "user"
    ADMIN = "admin"


class TrangThaiNguoiDung(StrEnum):
    ACTIVE = "active"
    BLOCKED = "blocked"


class TrangThaiNoiDung(StrEnum):
    """Trạng thái MonAn/DiaDiem. `unverified`: pipeline không xác minh được nguồn, không hiển thị."""

    ACTIVE = "active"
    HIDDEN = "hidden"
    UNVERIFIED = "unverified"


class Buoi(StrEnum):
    SANG = "sang"
    TRUA = "trua"
    CHIEU = "chieu"
    TOI = "toi"
    KHUYA = "khuya"


BUA_AN_VAT = "an_vat"  # chip "Ăn vặt" trên Home: không phải buổi, chỉ ưu tiên món ăn vặt/chè/bánh
TEN_BUOI = {
    Buoi.SANG: "bữa sáng",
    Buoi.TRUA: "bữa trưa",
    Buoi.CHIEU: "buổi chiều",
    Buoi.TOI: "bữa tối",
    Buoi.KHUYA: "ăn khuya",
}


class ThoiTiet(StrEnum):
    NONG = "nong"
    MAT = "mat"
    LANH = "lanh"
    MUA = "mua"


class LoaiGoiY(StrEnum):
    MON_AN = "mon_an"
    DIA_DIEM = "dia_diem"


class LoaiSoThich(StrEnum):
    VI = "vi"
    KIEU = "kieu"


class LoaiThuThap(StrEnum):
    MON_AN = "mon_an"
    DIA_DIEM = "dia_diem"
    TAT_CA = "tat_ca"


DANH_MUC_MON = (
    "Bún - Bánh canh - Mì",
    "Bánh Huế",
    "Cơm - Cháo",
    "Chè - Tráng miệng",
    "Ăn vặt",
    "Món chay",
    "Món mặn khác",
)

# Tên tag lưu thẳng vào SoThich.tenSoThich (app hiển thị làm chip). Gemini chỉ được chọn trong các giá trị này.
VI_MON = ("Cay", "Ngọt", "Chua", "Mặn", "Đậm đà", "Thanh đạm", "Béo")
KIEU_MON = ("Món nước", "Món khô", "Bánh", "Chè - tráng miệng", "Ăn vặt", "Cơm", "Đồ uống")

CHE_DO_CHAY = "Ăn chay"
CHE_DO_AN = (CHE_DO_CHAY, "Ít dầu mỡ", "Ít đường", "Không hải sản")


class TrangThaiBaoCao(StrEnum):
    CHO_XU_LY = "CHO_XU_LY"
    DA_XU_LY = "DA_XU_LY"


class KetQuaChiTietBaoCao(StrEnum):
    """ChiTietBaoCao.ketQuaXuLy theo tài liệu. VI_PHAM: gỡ món khỏi quán bị báo cáo."""

    CHO_XU_LY = "CHO_XU_LY"
    VI_PHAM = "VI_PHAM"
    KHONG_VI_PHAM = "KHONG_VI_PHAM"


# Mã OTP đặt lại mật khẩu
OTP_SO_LAN_SAI_TOI_DA = 5  # sai đủ số lần này thì mã bị hủy, phải gửi mã mới
OTP_GUI_LAI_SAU_GIAY = 60  # chống spam email: gửi lại mã sớm hơn thì bỏ qua


class LoaiThongBao(StrEnum):
    BAO_CAO = "BAO_CAO"  # admin đã xử lý báo cáo của người dùng
    MON_SCAN = "MON_SCAN"  # món người dùng đã scan vừa được bổ sung thông tin
    NHAC_BUA_AN = "NHAC_BUA_AN"  # sắp đến giờ ăn đã đặt trong NhuCauTheoNgay
    NGAY_RAM = "NGAY_RAM"  # mùng 1 / rằm âm lịch
    THOI_TIET = "THOI_TIET"  # gợi ý món theo thời tiết, mỗi ngày 1 lần


NHAC_BUA_AN_TRUOC_PHUT = 30
GIO_GUI_NGAY_RAM = 6
GIO_GUI_THOI_TIET = 7
