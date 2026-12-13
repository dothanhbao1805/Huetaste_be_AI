"""Lưu dinh dưỡng và nguồn cho 100 g món ăn đã chế biến."""

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for cot in ("nangLuongKcal", "damG", "carbohydrateG", "chatBeoG"):
        op.add_column("MonAn", sa.Column(cot, sa.Numeric(8, 3), nullable=True))
    op.add_column("MonAn", sa.Column("nguonDinhDuong", sa.Text(), nullable=True))
    op.add_column("MonAn", sa.Column("lanTraDinhDuong", sa.TIMESTAMP(), nullable=True))


def downgrade() -> None:
    for cot in ("lanTraDinhDuong", "nguonDinhDuong", "chatBeoG", "carbohydrateG", "damG", "nangLuongKcal"):
        op.drop_column("MonAn", cot)
