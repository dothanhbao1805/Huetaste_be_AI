"""Gỡ bảng chỉ mục vector đã được tạo trong migration 0010."""

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_table("VectorNoiDung")


def downgrade() -> None:
    op.create_table(
        "VectorNoiDung",
        sa.Column("idVectorNoiDung", sa.CHAR(36), primary_key=True, server_default=sa.text("(uuid())")),
        sa.Column("idMonAn", sa.CHAR(36), nullable=True),
        sa.Column("idDiaDiem", sa.CHAR(36), nullable=True),
        sa.Column("noiDungNhung", sa.Text(), nullable=False),
        sa.Column("maBam", sa.String(64), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("vector", sa.Text(), nullable=False),
        sa.Column(
            "ngayCapNhat", sa.TIMESTAMP(), nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(
            ["idMonAn"], ["MonAn.idMonAn"], name="fk_vector_monan", ondelete="CASCADE", onupdate="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["idDiaDiem"], ["DiaDiem.idDiaDiem"], name="fk_vector_diadiem", ondelete="CASCADE", onupdate="CASCADE",
        ),
        sa.UniqueConstraint("idMonAn", name="uq_vector_monan"),
        sa.UniqueConstraint("idDiaDiem", name="uq_vector_diadiem"),
    )
