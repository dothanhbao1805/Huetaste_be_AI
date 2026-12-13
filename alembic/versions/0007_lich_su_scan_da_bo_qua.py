"""LichSuScan.daBoQua: admin ẩn món khỏi danh sách "món scan không lưu"

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-22
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("LichSuScan") as batch:
        batch.add_column(sa.Column("daBoQua", sa.Boolean(), nullable=False, server_default=sa.text("0")))


def downgrade() -> None:
    with op.batch_alter_table("LichSuScan") as batch:
        batch.drop_column("daBoQua")
