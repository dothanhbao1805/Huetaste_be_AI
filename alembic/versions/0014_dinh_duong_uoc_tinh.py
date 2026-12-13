"""Lưu model, nguyên liệu định lượng và dấu vết ước tính dinh dưỡng."""

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("MonAn", sa.Column("chiTietUocTinhDinhDuong", sa.JSON(none_as_null=True), nullable=True))


def downgrade() -> None:
    # Các số này không còn thông tin phương pháp khi bỏ cột ước tính.
    op.execute(sa.text("""
        UPDATE MonAn
        SET nangLuongKcal = NULL, damG = NULL, carbohydrateG = NULL, chatBeoG = NULL, lanTraDinhDuong = NULL
        WHERE chiTietUocTinhDinhDuong IS NOT NULL AND (nguonDinhDuong IS NULL OR nguonDinhDuong = '')
    """))
    op.drop_column("MonAn", "chiTietUocTinhDinhDuong")
