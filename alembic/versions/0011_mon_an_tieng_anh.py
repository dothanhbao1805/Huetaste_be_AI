"""Lưu tên hiển thị và mô tả tiếng Anh của món ăn."""

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("MonAn", sa.Column("tenHienThiEn", sa.String(255), nullable=True))
    op.add_column("MonAn", sa.Column("moTaEn", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("MonAn", "moTaEn")
    op.drop_column("MonAn", "tenHienThiEn")
