"""0.27.0 settlement void + credit void + admin password hash

Revision ID: d7f1a2b3c4d5
Revises: c9e1f2a3b4c5
Create Date: 2026-12-24 16:00:00.000000

0.27.0：结算红冲留痕（settlements.voided_at/void_reason、credit_records.voided_at）
与管理端自助改密码（site_settings.admin_password_hash / admin_pwd_ver 会话版本号）。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d7f1a2b3c4d5"
down_revision: Union[str, Sequence[str], None] = "c9e1f2a3b4c5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("settlements", sa.Column("voided_at", sa.DateTime(), nullable=True))
    op.add_column("settlements", sa.Column(
        "void_reason", sa.String(length=120), server_default="", nullable=False))
    op.add_column("credit_records", sa.Column("voided_at", sa.DateTime(), nullable=True))
    op.add_column("site_settings", sa.Column(
        "admin_password_hash", sa.String(length=256), server_default="", nullable=False))
    op.add_column("site_settings", sa.Column(
        "admin_pwd_ver", sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    op.drop_column("site_settings", "admin_pwd_ver")
    op.drop_column("site_settings", "admin_password_hash")
    op.drop_column("credit_records", "voided_at")
    op.drop_column("settlements", "void_reason")
    op.drop_column("settlements", "voided_at")
