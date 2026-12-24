from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (Index("ix_users_phone", "phone"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    openid: Mapped[str] = mapped_column(unique=True)
    nickname: Mapped[str | None]
    phone: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Address(Base):
    """用户地址簿条目（tag 如 家/公司；contact 保留兼容旧端，拆分为 contact_name/phone）。"""

    __tablename__ = "addresses"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    tag: Mapped[str]
    text: Mapped[str]
    contact: Mapped[str]
    contact_name: Mapped[str] = mapped_column(default="")
    phone: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    pricing_type: Mapped[str]  # "weight" | "unit"
    unit: Mapped[str] = mapped_column(default="")  # 计价单位快照来源：weight 固定 kg，unit 如 台/个/件/只/捆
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
        Index("ix_orders_verify_code", "verify_code"),
        Index("ix_orders_slot_date", "slot_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_no: Mapped[str | None] = mapped_column(unique=True)
    type: Mapped[str]  # "pickup" | "dropoff" | "walkin"
    status: Mapped[str]
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    address: Mapped[str | None]
    time_slot: Mapped[str | None]
    slot_date: Mapped[str | None] = mapped_column(default=None)  # YYYY-MM-DD
    verify_code: Mapped[str | None] = mapped_column(default=None)  # 6 位数字核销码
    contact_name: Mapped[str] = mapped_column(default="")
    contact_phone: Mapped[str] = mapped_column(default="")
    remark: Mapped[str] = mapped_column(default="")
    accepted_at: Mapped[datetime | None] = mapped_column(default=None)
    done_at: Mapped[datetime | None] = mapped_column(default=None)
    cancelled_at: Mapped[datetime | None] = mapped_column(default=None)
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
    method: Mapped[str]  # "wechat_transfer" | "cash" | "credit"
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))  # 实际应付/已付 = gross_amount - discount_amount
    gross_amount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), default=None)  # 明细原价合计
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"))  # 抹零/议价优惠
    remark: Mapped[str | None] = mapped_column(default=None)  # 议价/抹零留痕说明
    idempotency_key: Mapped[str | None] = mapped_column(unique=True)  # 客户端幂等键：重放返回原结算
    voided_at: Mapped[datetime | None] = mapped_column(default=None)  # 红冲作废时间（留痕不删行）
    void_reason: Mapped[str] = mapped_column(default="")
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
    mixed_batch_id: Mapped[int | None] = mapped_column(ForeignKey("mixed_batches.id"))
    note: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SiteSettings(Base):
    """站点信息单例：全站仅一行（id 恒为 1）。小程序与管理员共读，管理端可编辑。"""

    __tablename__ = "site_settings"
    __table_args__ = (CheckConstraint("id = 1", name="ck_site_settings_singleton"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(default="仓笑")
    hours: Mapped[str] = mapped_column(default="周一至周日 8:30–19:30")
    addr: Mapped[str] = mapped_column(default="青山区 建设一路 128 号")
    phone: Mapped[str] = mapped_column(default="")
    # 问一问引擎（0.13.0）：主用供应商（另一家自动为备）；rule=纯规则；模型留空 = 供应商默认
    llm_provider: Mapped[str] = mapped_column(default="minimax")
    llm_primary_model: Mapped[str] = mapped_column(default="")
    llm_backup_model: Mapped[str] = mapped_column(default="")
    llm_auto_refresh: Mapped[bool] = mapped_column(default=False)
    admin_password_hash: Mapped[str] = mapped_column(default="")  # 自助改密后 PBKDF2 哈希，空=用环境变量口令
    admin_pwd_ver: Mapped[int] = mapped_column(default=0)  # 密码版本号：改密自增，旧会话 token 立即失效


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


class CreditRecord(Base):
    """赊账欠款流水：debit=挂账发生，credit=还款冲销；余额由流水 SUM 聚合。"""

    __tablename__ = "credit_records"
    __table_args__ = (Index("ix_credit_records_key_id", "customer_key", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    customer_key: Mapped[str]  # 有 user_id 用 "u:<id>"，散客手机号用 "p:<phone>"
    customer_name: Mapped[str] = mapped_column(default="")
    phone: Mapped[str] = mapped_column(default="")
    kind: Mapped[str]  # "debit" | "credit"
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    settlement_id: Mapped[int | None] = mapped_column(ForeignKey("settlements.id"))
    memo: Mapped[str | None]
    voided_at: Mapped[datetime | None] = mapped_column(default=None)  # 挂账被红冲冲销时间
    idempotency_key: Mapped[str | None] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class MixedBatch(Base):
    """混装统货一口价收购批次（明细挂「混装暂存」系统品类，拆包时按批次转入真实品类）。"""

    __tablename__ = "mixed_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_no: Mapped[str] = mapped_column(unique=True)
    gross_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"))
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    method: Mapped[str]  # cash | wechat_transfer | credit
    total_weight: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    remaining_weight: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    status: Mapped[str]  # open | closed
    settlement_id: Mapped[int | None] = mapped_column(ForeignKey("settlements.id"))
    memo: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class MixedBatchItem(Base):
    """混装批次拆包分拣入库记录。"""

    __tablename__ = "mixed_batch_items"
    __table_args__ = (Index("ix_mixed_batch_items_batch_id", "batch_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("mixed_batches.id"))
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    weight: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class MixedBatchSort(Base):
    """混装批次拆包分拣批次头：幂等键防重复提交与损耗审计。"""

    __tablename__ = "mixed_batch_sorts"
    __table_args__ = (Index("ix_mixed_batch_sorts_batch_id", "batch_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("mixed_batches.id"))
    idempotency_key: Mapped[str | None] = mapped_column(unique=True)
    sorted_weight: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    loss_weight: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PushSubscription(Base):
    """微信订阅消息可用额度：用户每次 tap 授权累加 1，发送成功扣减 1。"""

    __tablename__ = "push_subscriptions"
    __table_args__ = (UniqueConstraint("user_id", "template_id", name="uq_push_sub_user_tpl"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    template_id: Mapped[str]
    quota: Mapped[int] = mapped_column(default=0)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class NotificationLog(Base):
    """服务通知发送日志与幂等防重（order_id + template_type + dedup_key 唯一）。"""

    __tablename__ = "notification_logs"
    __table_args__ = (
        UniqueConstraint("order_id", "template_type", "dedup_key", name="uq_notification_logs_dedup"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"))
    template_type: Mapped[str]
    dedup_key: Mapped[str] = mapped_column(default="")
    status: Mapped[str]  # sent | failed | skipped
    detail: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
