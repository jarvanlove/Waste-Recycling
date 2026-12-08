"""settlements idempotency key

Revision ID: 7a3c9f2e1b04
Revises: 50bc1cd6309e
Create Date: 2026-12-08 17:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7a3c9f2e1b04'
down_revision: Union[str, Sequence[str], None] = '50bc1cd6309e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 客户端幂等键：网络重试重放时按 key 返回原结算。多 NULL 共存（Postgres unique 语义）。
    op.add_column('settlements', sa.Column('idempotency_key', sa.String(length=64), nullable=True))
    op.create_unique_constraint('uq_settlements_idempotency_key', 'settlements', ['idempotency_key'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('uq_settlements_idempotency_key', 'settlements', type_='unique')
    op.drop_column('settlements', 'idempotency_key')
