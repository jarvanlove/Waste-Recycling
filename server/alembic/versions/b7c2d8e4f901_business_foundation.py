"""0.22.0 后端地基：地址拆分、订单联系/核销/时间戳、品类单位、抹零/议价、赊账、混装、通知表

Revision ID: b7c2d8e4f901
Revises: a1b2c3d4e5f6
Create Date: 2026-12-23

手写迁移（禁 autogenerate 防漂移）：列/索引与 app/models/entities.py 严格一一对应。
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "b7c2d8e4f901"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # users 手机号查询索引（非唯一：家人可共用手机号）
    op.create_index("ix_users_phone", "users", ["phone"])

    # addresses 拆分联系人/手机号，并从存量 contact 回填手机号
    op.add_column("addresses", sa.Column("contact_name", sa.String(), nullable=False, server_default=""))
    op.add_column("addresses", sa.Column("phone", sa.String(), nullable=False, server_default=""))
    op.execute("""
        UPDATE addresses
        SET phone = substring(contact from '1[0-9]{10}')
        WHERE contact ~ '1[0-9]{10}'
    """)
    op.execute("""
        UPDATE addresses
        SET contact_name = btrim(regexp_replace(contact, '1[0-9]{10}', '', 'g'), E' ·　\\t')
        WHERE phone <> ''
    """)
    op.alter_column("addresses", "contact_name", server_default=None)
    op.alter_column("addresses", "phone", server_default=None)

    # categories.unit：weight→kg，unit→台
    op.add_column("categories", sa.Column("unit", sa.String(), nullable=False, server_default=""))
    op.execute("UPDATE categories SET unit = CASE WHEN pricing_type = 'unit' THEN '台' ELSE 'kg' END")
    op.alter_column("categories", "unit", server_default=None)

    # 系统内置虚拟叶子品类「混装暂存」（挂在「其他」大类下，无 PriceItem 不进价目表）
    op.execute("""
        INSERT INTO categories (name, parent_id, pricing_type, unit, sort)
        SELECT '其他', NULL, 'weight', 'kg', 99
        WHERE NOT EXISTS (SELECT 1 FROM categories WHERE name = '其他' AND parent_id IS NULL)
    """)
    op.execute("""
        INSERT INTO categories (name, parent_id, pricing_type, unit, sort)
        SELECT '混装暂存', p.id, 'weight', 'kg', 99
        FROM categories p
        WHERE p.name = '其他' AND p.parent_id IS NULL
          AND NOT EXISTS (SELECT 1 FROM categories c WHERE c.name = '混装暂存' AND c.parent_id = p.id)
        LIMIT 1
    """)

    # orders 联系/备注/日期/核销码/状态时间戳与索引
    op.add_column("orders", sa.Column("contact_name", sa.String(), nullable=False, server_default=""))
    op.add_column("orders", sa.Column("contact_phone", sa.String(), nullable=False, server_default=""))
    op.add_column("orders", sa.Column("remark", sa.String(), nullable=False, server_default=""))
    op.add_column("orders", sa.Column("slot_date", sa.String(), nullable=True))
    op.add_column("orders", sa.Column("verify_code", sa.String(), nullable=True))
    op.add_column("orders", sa.Column("accepted_at", sa.DateTime(), nullable=True))
    op.add_column("orders", sa.Column("done_at", sa.DateTime(), nullable=True))
    op.add_column("orders", sa.Column("cancelled_at", sa.DateTime(), nullable=True))
    op.execute("""
        UPDATE orders SET
          cancelled_at = CASE WHEN status = 'cancelled' THEN created_at END,
          done_at = CASE WHEN status = 'done' THEN created_at END
        WHERE status IN ('cancelled', 'done')
    """)
    op.alter_column("orders", "contact_name", server_default=None)
    op.alter_column("orders", "contact_phone", server_default=None)
    op.alter_column("orders", "remark", server_default=None)
    op.create_index("ix_orders_verify_code", "orders", ["verify_code"])
    op.create_index("ix_orders_slot_date", "orders", ["slot_date"])

    # settlements 原价/抹零优惠/议价备注；method 为 varchar 无 enum 约束，天然支持 credit
    op.add_column("settlements", sa.Column("gross_amount", sa.Numeric(10, 2), nullable=True))
    op.add_column("settlements", sa.Column("discount_amount", sa.Numeric(10, 2), nullable=False, server_default="0"))
    op.add_column("settlements", sa.Column("remark", sa.String(), nullable=True))
    op.execute("UPDATE settlements SET gross_amount = amount WHERE gross_amount IS NULL")
    op.alter_column("settlements", "discount_amount", server_default=None)

    # 赊账流水表
    op.create_table(
        "credit_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("customer_key", sa.String(), nullable=False),
        sa.Column("customer_name", sa.String(), nullable=False),
        sa.Column("phone", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("amount", sa.Numeric(10, 2), nullable=False),
        sa.Column("settlement_id", sa.Integer(), sa.ForeignKey("settlements.id"), nullable=True),
        sa.Column("memo", sa.String(), nullable=True),
        sa.Column("idempotency_key", sa.String(), unique=True, nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_credit_records_key_id", "credit_records", ["customer_key", "id"])

    # 混装批次与拆包明细表（先建批次，再给库存流水加 FK）
    op.create_table(
        "mixed_batches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("batch_no", sa.String(), unique=True, nullable=False),
        sa.Column("gross_amount", sa.Numeric(10, 2), nullable=False),
        sa.Column("discount_amount", sa.Numeric(10, 2), nullable=False),
        sa.Column("amount", sa.Numeric(10, 2), nullable=False),
        sa.Column("method", sa.String(), nullable=False),
        sa.Column("total_weight", sa.Numeric(10, 2), nullable=False),
        sa.Column("remaining_weight", sa.Numeric(10, 2), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("settlement_id", sa.Integer(), sa.ForeignKey("settlements.id"), nullable=True),
        sa.Column("memo", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "mixed_batch_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("mixed_batches.id"), nullable=False),
        sa.Column("category_id", sa.Integer(), sa.ForeignKey("categories.id"), nullable=False),
        sa.Column("weight", sa.Numeric(10, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_mixed_batch_items_batch_id", "mixed_batch_items", ["batch_id"])

    op.add_column("inventory_flows", sa.Column("mixed_batch_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_inventory_flows_mixed_batch_id", "inventory_flows", "mixed_batches",
        ["mixed_batch_id"], ["id"],
    )

    # 微信订阅消息额度与发送防重日志
    op.create_table(
        "push_subscriptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("template_id", sa.String(), nullable=False),
        sa.Column("quota", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "template_id", name="uq_push_sub_user_tpl"),
    )
    op.alter_column("push_subscriptions", "quota", server_default=None)

    op.create_table(
        "notification_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=True),
        sa.Column("template_type", sa.String(), nullable=False),
        sa.Column("dedup_key", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("detail", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("order_id", "template_type", "dedup_key", name="uq_notification_logs_dedup"),
    )


def downgrade() -> None:
    op.drop_table("notification_logs")
    op.drop_table("push_subscriptions")

    op.drop_constraint("fk_inventory_flows_mixed_batch_id", "inventory_flows", type_="foreignkey")
    op.drop_column("inventory_flows", "mixed_batch_id")

    op.drop_index("ix_mixed_batch_items_batch_id", table_name="mixed_batch_items")
    op.drop_table("mixed_batch_items")
    op.drop_table("mixed_batches")

    op.drop_index("ix_credit_records_key_id", table_name="credit_records")
    op.drop_table("credit_records")

    op.drop_index("ix_orders_slot_date", table_name="orders")
    op.drop_index("ix_orders_verify_code", table_name="orders")
    for col in ("cancelled_at", "done_at", "accepted_at", "verify_code", "slot_date",
                "remark", "contact_phone", "contact_name"):
        op.drop_column("orders", col)

    op.drop_column("settlements", "remark")
    op.drop_column("settlements", "discount_amount")
    op.drop_column("settlements", "gross_amount")

    op.execute("DELETE FROM categories WHERE name = '混装暂存' AND parent_id IS NOT NULL")
    op.drop_column("categories", "unit")

    op.drop_column("addresses", "phone")
    op.drop_column("addresses", "contact_name")

    op.drop_index("ix_users_phone", table_name="users")
