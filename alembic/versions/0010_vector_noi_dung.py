"""VectorNoiDung: vector embedding của món/quán cho chatbot tìm theo nghĩa (RAG)

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-07
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: Union[str, None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _fk(cot: str, bang: str, ten: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([cot], [f"{bang}.{cot}"], name=ten, ondelete="CASCADE", onupdate="CASCADE")


def upgrade() -> None:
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
            "ngayCapNhat",
            sa.TIMESTAMP(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
        ),
        _fk("idMonAn", "MonAn", "fk_vector_monan"),
        _fk("idDiaDiem", "DiaDiem", "fk_vector_diadiem"),
        sa.UniqueConstraint("idMonAn", name="uq_vector_monan"),
        sa.UniqueConstraint("idDiaDiem", name="uq_vector_diadiem"),
    )


def downgrade() -> None:
    op.drop_table("VectorNoiDung")
