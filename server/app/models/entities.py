from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    openid: Mapped[str] = mapped_column(unique=True)
    nickname: Mapped[str | None]
    phone: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Address(Base):
    """用户地址簿条目（tag 如 家/公司；contact 为联系人+电话一行）。"""

    __tablename__ = "addresses"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    tag: Mapped[str]
    text: Mapped[str]
    contact: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    pricing_type: Mapped[str]  # "weight" | "unit"
    sort: Mapped[int] = mapped_column(default=0)

    parent: Mapped["Category | None"] = relationship(remote_side=[id])


class PriceList(Base):
    __tablename__ = "price_lists"

    id: Mapped[int] = mapped_column(primary_key=True)
    effective_date: Mapped[str] = mapped_column(unique=True)


class PriceItem(Base):
    __tablename__ = "price_items"
    __table_args__ = (UniqueConstraint("price_list_id", "category_id", name="uq_price_items_list_category"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    price_list_id: Mapped[int] = mapped_column(ForeignKey("price_lists.id"))
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    unit: Mapped[str]  # "kg" | "台"


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        Index("ix_orders_status_created_at_id", "status", "created_at", "id"),
        Index("ix_orders_user_id_created_at_id", "user_id", "created_at", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_no: Mapped[str | None] = mapped_column(unique=True)  # 骨架阶段可空，业务任务补生成规则
    type: Mapped[str]  # "pickup" | "dropoff"
    status: Mapped[str]
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    address: Mapped[str | None]
    time_slot: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (Index("ix_order_items_order_id", "order_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    pricing_type: Mapped[str]  # "weight" | "unit"
    weight: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    quantity: Mapped[int | None]
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))


class Settlement(Base):
    __tablename__ = "settlements"
    __table_args__ = (
        Index("ix_settlements_created_at_id", "created_at", "id"),
        Index("ix_settlements_order_id_id", "order_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"))
    method: Mapped[str]  # "wechat_transfer" | "cash"
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    idempotency_key: Mapped[str | None] = mapped_column(unique=True)  # 客户端幂等键：重放返回原结算
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Sale(Base):
    """卖货登记：卖给下游的收入（V1 只记一笔金额+摘要，按品类出库属库存切片）。"""

    __tablename__ = "sales"
    __table_args__ = (Index("ix_sales_created_at_id", "created_at", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    memo: Mapped[str]
    method: Mapped[str]  # "wechat_transfer" | "cash"
    idempotency_key: Mapped[str | None] = mapped_column(unique=True)  # 客户端幂等键：重放返回原卖货（0.15.0）
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class InventoryFlow(Base):
    """库存流水：入库=收货（结算自动写入），V1 只记流水不做精细库存。

    按重品类记 weight、quantity 为 NULL；按件品类记 quantity、weight 为 NULL。
    """

    __tablename__ = "inventory_flows"
    __table_args__ = (
        Index("ix_inventory_flows_category_direction_created", "category_id", "direction", "created_at", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    direction: Mapped[str]  # "in" | "out"
    weight: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    quantity: Mapped[int | None]
    settlement_id: Mapped[int | None] = mapped_column(ForeignKey("settlements.id"))
    sale_id: Mapped[int | None] = mapped_column(ForeignKey("sales.id"))  # 卖货出库对账外键（0.15.0）
    note: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SiteSettings(Base):
    """站点信息单例：全站仅一行（id 恒为 1）。小程序与管理员共读，管理端可编辑。"""

    __tablename__ = "site_settings"
    __table_args__ = (CheckConstraint("id = 1", name="ck_site_settings_singleton"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(default="昨日仓")
    hours: Mapped[str] = mapped_column(default="周一至周日 8:30–19:30")
    addr: Mapped[str] = mapped_column(default="青山区 建设一路 128 号")
    phone: Mapped[str] = mapped_column(default="")
    # 问一问引擎（0.13.0）：主用供应商（另一家自动为备）；rule=纯规则；模型留空 = 供应商默认
    llm_provider: Mapped[str] = mapped_column(default="minimax")
    llm_primary_model: Mapped[str] = mapped_column(default="")
    llm_backup_model: Mapped[str] = mapped_column(default="")
    llm_auto_refresh: Mapped[bool] = mapped_column(default=False)


class AgentSession(Base):
    __tablename__ = "agent_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AgentMessage(Base):
    __tablename__ = "agent_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("agent_sessions.id"))
    role: Mapped[str]  # "user" | "assistant" | "tool"
    content: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PriceChangeLog(Base):
    __tablename__ = "price_change_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    price_item_id: Mapped[int] = mapped_column(ForeignKey("price_items.id"))
    old_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    new_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    changed_at: Mapped[datetime] = mapped_column(server_default=func.now())
