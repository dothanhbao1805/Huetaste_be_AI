import uuid
from datetime import datetime

from sqlalchemy import TIMESTAMP, Boolean, ForeignKey, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UUIDChar36


class ThongBao(Base):
    """Thông báo gửi tới người dùng (migration 0009, ngoài tài liệu gốc).

    `khoaChongTrung` (vd `thoi_tiet:2026-11-28`, `bao_cao:<id>`): mỗi người chỉ có 1 thông báo cho mỗi khóa,
    nên các thông báo theo giờ được tạo lúc app hỏi mà không bị lặp.
    """

    __tablename__ = "ThongBao"
    __table_args__ = (UniqueConstraint("idNguoiDung", "khoaChongTrung", name="uq_thongbao_khoa"),)

    idThongBao: Mapped[uuid.UUID] = mapped_column(UUIDChar36, primary_key=True, default=uuid.uuid4)
    idNguoiDung: Mapped[uuid.UUID] = mapped_column(
        UUIDChar36,
        ForeignKey("NguoiDung.idNguoiDung", name="fk_tb_nguoidung", ondelete="CASCADE", onupdate="CASCADE"),
        nullable=False,
    )
    loai: Mapped[str] = mapped_column(String(30), nullable=False)
    tieuDe: Mapped[str] = mapped_column(String(255), nullable=False)
    noiDung: Mapped[str] = mapped_column(Text, nullable=False)
    idMonAn: Mapped[uuid.UUID | None] = mapped_column(
        UUIDChar36,
        ForeignKey("MonAn.idMonAn", name="fk_tb_monan", ondelete="SET NULL", onupdate="CASCADE"),
        nullable=True,
    )
    idDiaDiem: Mapped[uuid.UUID | None] = mapped_column(
        UUIDChar36,
        ForeignKey("DiaDiem.idDiaDiem", name="fk_tb_diadiem", ondelete="SET NULL", onupdate="CASCADE"),
        nullable=True,
    )
    idBaoCao: Mapped[uuid.UUID | None] = mapped_column(
        UUIDChar36,
        ForeignKey("BaoCao.idBaoCao", name="fk_tb_baocao", ondelete="SET NULL", onupdate="CASCADE"),
        nullable=True,
    )
    khoaChongTrung: Mapped[str] = mapped_column(String(100), nullable=False)
    daDoc: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("0"))
    ngayTao: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False, server_default=func.now())
