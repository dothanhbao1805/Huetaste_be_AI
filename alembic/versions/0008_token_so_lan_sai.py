"""TokenDatLaiMatKhau.soLanSai: đếm số lần nhập sai mã OTP đặt lại mật khẩu

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-28
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("TokenDatLaiMatKhau") as batch:
        batch.add_column(sa.Column("soLanSai", sa.Integer(), nullable=False, server_default=sa.text("0")))


def downgrade() -> None:
    with op.batch_alter_table("TokenDatLaiMatKhau") as batch:
        batch.drop_column("soLanSai")
