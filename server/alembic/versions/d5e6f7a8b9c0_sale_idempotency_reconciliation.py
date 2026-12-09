"""sale idempotency key + inventory_flows.sale_id

Revision ID: d5e6f7a8b9c0
Revises: c4d8e2a61f09
Create Date: 2026-12-09 13:30:00.000000

0.15.0（V2）：
- sales.idempotency_key：客户端幂等键（NULL 不参与唯一），重试重放原卖货回执，不重复减库存
- inventory_flows.sale_id：卖货出库流水的对账外键（与 settlement_id 同形）
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd5e6f7a8b9c0'
down_revision: Union[str, Sequence[str], None] = 'c4d8e2a61f09'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('sales', sa.Column('idempotency_key', sa.String(length=64), nullable=True))
    op.create_unique_constraint('uq_sales_idempotency_key', 'sales', ['idempotency_key'])
    op.add_column('inventory_flows', sa.Column('sale_id', sa.Integer(), nullable=True))
    op.create_foreign_key('inventory_flows_sale_id_fkey', 'inventory_flows', 'sales', ['sale_id'], ['id'])


def downgrade() -> None:
    """Downgrade schema（带防护：新列已有业务数据时拒绝，避免静默丢失对账/幂等信息）。

    0.15.0 修复轮：先加表锁再计数——堵住「计数为零后、删列前服务又写入新数据」的竞态
    （三镜 medium 共识）；锁与检查在同一迁移事务内，写入方会等待或失败而非静默丢数据。
    """
    op.execute("LOCK TABLE sales, inventory_flows IN ACCESS EXCLUSIVE MODE")
    bind = op.get_bind()
    keyed_sales = bind.execute(
        sa.text("SELECT count(*) FROM sales WHERE idempotency_key IS NOT NULL")
    ).scalar()
    linked_flows = bind.execute(
        sa.text("SELECT count(*) FROM inventory_flows WHERE sale_id IS NOT NULL")
    ).scalar()
    if keyed_sales or linked_flows:
        raise RuntimeError(
            f"存在 {keyed_sales} 条带幂等键的卖货、{linked_flows} 条挂 sale_id 的库存流水，"
            "downgrade 会丢失这些信息。请先导出或清理，或保持当前版本。"
        )
    op.drop_constraint('inventory_flows_sale_id_fkey', 'inventory_flows', type_='foreignkey')
    op.drop_column('inventory_flows', 'sale_id')
    op.drop_constraint('uq_sales_idempotency_key', 'sales', type_='unique')
    op.drop_column('sales', 'idempotency_key')
