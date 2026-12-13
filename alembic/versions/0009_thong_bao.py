"""ThongBao: thông báo gửi tới người dùng (báo cáo, món scan, nhắc bữa ăn, ngày rằm, thời tiết)

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-28
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _fk(cot: str, bang: str, ten: str, khi_xoa: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([cot], [f"{bang}.{cot}"], name=ten, ondelete=khi_xoa, onupdate="CASCADE")


def upgrade() -> None:
    op.create_table(
        "ThongBao",
        sa.Column("idThongBao", sa.CHAR(36), primary_key=True, server_default=sa.text("(uuid())")),
        sa.Column("idNguoiDung", sa.CHAR(36), nullable=False),
        sa.Column("loai", sa.String(30), nullable=False),
        sa.Column("tieuDe", sa.String(255), nullable=False),
        sa.Column("noiDung", sa.Text(), nullable=False),
        sa.Column("idMonAn", sa.CHAR(36), nullable=True),
        sa.Column("idDiaDiem", sa.CHAR(36), nullable=True),
        sa.Column("idBaoCao", sa.CHAR(36), nullable=True),
        sa.Column("khoaChongTrung", sa.String(100), nullable=False),
        sa.Column("daDoc", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("ngayTao", sa.TIMESTAMP(), nullable=False, server_default=sa.func.now()),
        _fk("idNguoiDung", "NguoiDung", "fk_tb_nguoidung", "CASCADE"),
        _fk("idMonAn", "MonAn", "fk_tb_monan", "SET NULL"),
        _fk("idDiaDiem", "DiaDiem", "fk_tb_diadiem", "SET NULL"),
        _fk("idBaoCao", "BaoCao", "fk_tb_baocao", "SET NULL"),
        sa.UniqueConstraint("idNguoiDung", "khoaChongTrung", name="uq_thongbao_khoa"),
    )


def downgrade() -> None:
    op.drop_table("ThongBao")
