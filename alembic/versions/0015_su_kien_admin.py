"""Lưu sự kiện báo cáo để web admin có thể kết nối lại và đọc tiếp."""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    moc = op.create_table(
        "MocSuKienAdmin",
        sa.Column("idMocSuKienAdmin", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("soThuTu", sa.BigInteger(), nullable=False),
        mysql_engine="InnoDB",
    )
    op.bulk_insert(moc, [{"idMocSuKienAdmin": 1, "soThuTu": 0}])
    op.create_table(
        "SuKienAdmin",
        sa.Column("idSuKienAdmin", sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column("loai", sa.String(32), nullable=False),
        sa.Column("idBaoCao", sa.CHAR(36), nullable=False),
        mysql_engine="InnoDB",
    )


def downgrade() -> None:
    op.drop_table("SuKienAdmin")
    op.drop_table("MocSuKienAdmin")
