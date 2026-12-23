"""0.25.0 混装分拣批次头（幂等与损耗审计）

Revision ID: c9e1f2a3b4c5
Revises: b7c2d8e4f901
Create Date: 2026-12-23

手写迁移（禁 autogenerate 防漂移）：表/索引与 app/models/entities.py 一一对应。
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c9e1f2a3b4c5"
down_revision: Union[str, Sequence[str], None] = "b7c2d8e4f901"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "mixed_batch_sorts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("mixed_batches.id"), nullable=False),
        sa.Column("idempotency_key", sa.String(), unique=True, nullable=True),
        sa.Column("sorted_weight", sa.Numeric(10, 2), nullable=False),
        sa.Column("loss_weight", sa.Numeric(10, 2), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_mixed_batch_sorts_batch_id", "mixed_batch_sorts", ["batch_id"])


def downgrade() -> None:
    op.drop_index("ix_mixed_batch_sorts_batch_id", table_name="mixed_batch_sorts")
    op.drop_table("mixed_batch_sorts")
