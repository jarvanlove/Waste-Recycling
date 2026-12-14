"""hot query indexes for ledger, inventory, order hydration and board lists

Revision ID: e6f7a8b9c0d1
Revises: d5e6f7a8b9c0
Create Date: 2026-12-14 10:00:00.000000

0.20.0 数据库索引性能切片（手写迁移，禁止 autogenerate 以免带入 SiteSettings 既有漂移）：
- settlements(created_at, id) / (order_id, id)：台账日汇总与日期分页、今日摘要、按单查最新结算
- sales(created_at, id)：卖货日汇总与台账收入臂排序分页
- inventory_flows(category_id, direction, created_at, id)：净结余左前缀、品类+方向倒序流水免排序、卖货前结余校验
- order_items(order_id)：订单/台账/Agent 明细水化
- orders(status, created_at, id) / (user_id, created_at, id)：看板进行中列表、居民我的订单
"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'e6f7a8b9c0d1'
down_revision: Union[str, Sequence[str], None] = 'd5e6f7a8b9c0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (index_name, table_name, columns) —— 与 app.models.entities 的 __table_args__ 保持一一对应
INDEXES = [
    ('ix_settlements_created_at_id', 'settlements', ['created_at', 'id']),
    ('ix_settlements_order_id_id', 'settlements', ['order_id', 'id']),
    ('ix_sales_created_at_id', 'sales', ['created_at', 'id']),
    ('ix_inventory_flows_category_direction_created', 'inventory_flows', ['category_id', 'direction', 'created_at', 'id']),
    ('ix_order_items_order_id', 'order_items', ['order_id']),
    ('ix_orders_status_created_at_id', 'orders', ['status', 'created_at', 'id']),
    ('ix_orders_user_id_created_at_id', 'orders', ['user_id', 'created_at', 'id']),
]


def upgrade() -> None:
    """Upgrade schema（普通 CREATE INDEX 取 SHARE 锁阻塞写；15s 锁等待超时自动回滚，避免无限排队）。"""
    op.execute("SET LOCAL lock_timeout = '15s'")
    for name, table, columns in INDEXES:
        op.create_index(name, table, columns)


def downgrade() -> None:
    """Downgrade schema（不触碰业务数据；普通 DROP INDEX 取 ACCESS EXCLUSIVE 锁阻塞读写，15s 超时回滚）。"""
    op.execute("SET LOCAL lock_timeout = '15s'")
    for name, table, _columns in reversed(INDEXES):
        op.drop_index(name, table_name=table)
