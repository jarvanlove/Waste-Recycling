from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_serializer, field_validator, model_validator


class PriceItemOut(BaseModel):
    category_id: int
    category_name: str
    parent_name: str | None
    pricing_type: str
    unit_price: Decimal
    prev_price: Decimal | None
    unit: str

    @field_serializer("unit_price", "prev_price")
    def _serialize_price(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None


class TodayPricesOut(BaseModel):
    date: str
    effective_date: str | None
    items: list[PriceItemOut]


class CategoryPriceRow(BaseModel):
    category_id: int
    name: str
    parent_name: str | None
    pricing_type: str
    unit_price: Decimal | None
    prev_price: Decimal | None
    unit: str | None

    @field_serializer("unit_price", "prev_price")
    def _serialize_price(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None


class CategoriesOut(BaseModel):
    date: str
    published: bool
    items: list[CategoryPriceRow]


class PriceUpdateItem(BaseModel):
    category_id: int
    # 只允许正的、两位小数、Numeric(10,2) 范围内的金额，入口处拒绝而非依赖 DB 舍入
    unit_price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)


class PriceUpdateIn(BaseModel):
    items: list[PriceUpdateItem]

    @model_validator(mode="after")
    def _no_duplicate_categories(self) -> "PriceUpdateIn":
        ids = [item.category_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("同一批次不允许重复的 category_id")
        return self


class PriceChangeOut(BaseModel):
    category_name: str
    old_price: Decimal
    new_price: Decimal
    changed_at: str

    @field_serializer("old_price", "new_price")
    def _serialize_price(self, value: Decimal) -> str:
        return str(value)


class PriceChangesOut(BaseModel):
    items: list[PriceChangeOut]


class OrderItemIn(BaseModel):
    category_id: int
    # 按重品类必填（正、两位小数内）；按件品类必填正整数 —— 与品类计价方式的匹配在路由校验
    weight: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    quantity: int | None = Field(default=None, gt=0, le=9999)


class OrderCreateIn(BaseModel):
    type: Literal["pickup", "dropoff"]
    time_slot: str | None = None
    address: str | None = None
    items: list[OrderItemIn]

    @model_validator(mode="after")
    def _check(self) -> "OrderCreateIn":
        if not self.items:
            raise ValueError("订单至少需要一条明细")
        ids = [item.category_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("同一品类不允许重复")
        if self.type == "pickup":
            addr = (self.address or "").strip()
            slot = (self.time_slot or "").strip()
            if not addr or not slot:
                raise ValueError("上门单必须填写地址与预约时段")
            self.address, self.time_slot = addr, slot
        return self


class OrderItemOut(BaseModel):
    category_id: int
    category_name: str
    pricing_type: str
    weight: Decimal | None
    quantity: int | None
    unit_price: Decimal
    amount: Decimal
    unit: str

    @field_serializer("weight", "unit_price", "amount")
    def _serialize_decimal(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None


class OrderOut(BaseModel):
    id: int
    order_no: str
    type: str
    status: str
    time_slot: str | None
    address: str | None
    created_at: datetime
    items: list[OrderItemOut]
    total_estimated: Decimal
    settled_amount: Decimal | None = None  # 有结算记录时为实付
    settle_method: str | None = None
    settled_at: datetime | None = None  # 最新结算时间（结算记录列表用）

    @field_serializer("created_at")
    def _serialize_created_at(self, value: datetime) -> str:
        return value.isoformat()

    @field_serializer("settled_at")
    def _serialize_settled_at(self, value: datetime | None) -> str | None:
        return value.isoformat() if value is not None else None

    @field_serializer("total_estimated", "settled_amount")
    def _serialize_total(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None


class OrdersOut(BaseModel):
    items: list[OrderOut]


class BoardOrderOut(BaseModel):
    id: int
    order_no: str
    type: str
    status: str
    time_slot: str | None
    address: str | None
    created_at: datetime
    summary: str
    total_estimated: Decimal
    settled_amount: Decimal | None = None
    items: list[OrderItemOut]

    @field_serializer("created_at")
    def _serialize_created_at(self, value: datetime) -> str:
        return value.isoformat()

    @field_serializer("total_estimated", "settled_amount")
    def _serialize_total(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None


class BoardOut(BaseModel):
    pending: list[BoardOrderOut]
    accepted: list[BoardOrderOut]
    done_today: list[BoardOrderOut]
    today_settled_count: int
    today_settled_total: Decimal

    @field_serializer("today_settled_total")
    def _serialize_total(self, value: Decimal) -> str:
        return str(value)


class SlotUpdateIn(BaseModel):
    time_slot: str

    @field_validator("time_slot")
    @classmethod
    def _strip_nonempty(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("时段不能为空")
        return value


class SettleItemIn(BaseModel):
    category_id: int
    weight: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    quantity: int | None = Field(default=None, gt=0, le=9999)
    # 站长手改单价（不写价目表）；不填则取当前价目
    unit_price: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)


class SettlementCreateIn(BaseModel):
    order_id: int | None = None  # None=到店散客开单；给出=上门单称重完成
    items: list[SettleItemIn]
    method: Literal["wechat_transfer", "cash"]
    idempotency_key: str | None = Field(default=None, max_length=64)

    @field_validator("idempotency_key", mode="before")
    @classmethod
    def _key(cls, value):
        if not isinstance(value, str):
            return value
        value = value.strip()
        if "\x00" in value:
            raise ValueError("幂等键含非法字符")
        return value or None  # 空白 key 视同未传，简化客户端分支

    @model_validator(mode="after")
    def _check(self) -> "SettlementCreateIn":
        if not self.items:
            raise ValueError("结算至少需要一条明细")
        ids = [item.category_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("同一品类不允许重复")
        return self


class SettlementOut(BaseModel):
    order_id: int
    order_no: str
    amount: Decimal
    method: str

    @field_serializer("amount")
    def _serialize_amount(self, value: Decimal) -> str:
        return str(value)


class LedgerRow(BaseModel):
    created_at: datetime
    kind: Literal["expense", "income"]
    memo: str
    amount: Decimal  # 恒正，方向由 kind 表达
    method: str

    @field_serializer("created_at")
    def _serialize_created_at(self, value: datetime) -> str:
        return value.isoformat()

    @field_serializer("amount")
    def _serialize_amount(self, value: Decimal) -> str:
        return str(value)


class WeekPoint(BaseModel):
    label: str  # 周一..周六 / 今天
    expense: Decimal
    income: Decimal

    @field_serializer("expense", "income")
    def _serialize_amount(self, value: Decimal) -> str:
        return str(value)


class LedgerOut(BaseModel):
    today_expense: Decimal
    today_income: Decimal
    month_net: Decimal  # 本月收入 − 支出，可为负
    rows: list[LedgerRow]
    week: list[WeekPoint]
    total: int = 0
    page: int = 1
    page_size: int = 20

    @field_serializer("today_expense", "today_income", "month_net")
    def _serialize_amount(self, value: Decimal) -> str:
        return str(value)


class AddressIn(BaseModel):
    tag: str = Field(max_length=8)
    text: str = Field(max_length=120)
    contact: str = Field(max_length=40)

    @field_validator("tag", "text", "contact")
    @classmethod
    def _strip_nonempty(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("地址信息不能为空")
        if "\x00" in value:
            raise ValueError("地址信息含非法字符")  # NUL 会让 psycopg 写库抛 DataError → 500
        return value


class AddressOut(BaseModel):
    id: int
    tag: str
    text: str
    contact: str


class AddressesOut(BaseModel):
    items: list[AddressOut]


class SiteOut(BaseModel):
    name: str
    hours: str
    addr: str
    phone: str


class SiteIn(BaseModel):
    name: str = Field(min_length=1, max_length=20)
    hours: str = Field(min_length=1, max_length=40)
    addr: str = Field(min_length=1, max_length=80)
    phone: str = Field(default="", max_length=20)

    @field_validator("name", "hours", "addr", "phone", mode="before")
    @classmethod
    def _strip_and_reject_nul(cls, value: str) -> str:
        # before 模式：先剥离空白再做 min_length 判定，" " 不得绕过非空校验
        if not isinstance(value, str):
            return value  # 非字符串交给 pydantic 类型校验报 422
        value = value.strip()
        if "\x00" in value:
            raise ValueError("站点信息含非法字符")  # NUL 会让 psycopg 写库抛 DataError → 500
        return value


class LlmSettingsOut(BaseModel):
    """问一问引擎配置（管理端）；key 只回布尔状态，绝不外泄。"""

    llm_provider: str  # minimax=主用 MiniMax（DeepSeek 自动为备）| deepseek | rule=纯规则
    llm_primary_model: str  # 空 = 供应商默认模型
    llm_backup_model: str  # 备供应商模型；空 = 备供应商默认
    llm_auto_refresh: bool  # true = 调用前从官方 /models 取最新（10min 进程内缓存）
    minimax_configured: bool
    deepseek_configured: bool


class LlmSettingsIn(BaseModel):
    llm_provider: Literal["minimax", "deepseek", "rule"] = "minimax"
    llm_primary_model: str = Field(default="", max_length=64)
    llm_backup_model: str = Field(default="", max_length=64)
    llm_auto_refresh: bool = False

    @field_validator("llm_primary_model", "llm_backup_model", mode="before")
    @classmethod
    def _strip_and_reject_nul(cls, value: str) -> str:
        if not isinstance(value, str):
            return value
        value = value.strip()
        if "\x00" in value:
            raise ValueError("模型名含非法字符")
        return value


class CategoryOut(BaseModel):
    id: int
    name: str
    parent_id: int | None
    pricing_type: Literal["weight", "unit"]
    sort: int
    has_refs: bool
    child_count: int


class CategoriesTreeOut(BaseModel):
    items: list[CategoryOut]


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=20)
    parent_id: int | None = None
    pricing_type: Literal["weight", "unit"] = "weight"

    @field_validator("name", mode="before")
    @classmethod
    def _strip_and_reject_nul(cls, value: str) -> str:
        if not isinstance(value, str):
            return value
        value = value.strip()
        if "\x00" in value:
            raise ValueError("品类名含非法字符")
        return value


class CategoryUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=20)
    pricing_type: Literal["weight", "unit"] | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _strip_and_reject_nul(cls, value: str | None) -> str | None:
        if value is None or not isinstance(value, str):
            return value
        value = value.strip()
        if "\x00" in value:
            raise ValueError("品类名含非法字符")
        return value

    @model_validator(mode="after")
    def _at_least_one_field(self):
        if self.name is None and self.pricing_type is None:
            raise ValueError("至少提供一项修改")
        return self



class SaleCreateIn(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    memo: str
    method: Literal["wechat_transfer", "cash"]
    category_id: int | None = None  # 挂品类 = 同时记出库流水（0.11.0）；None = 纯收入记账
    weight: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    quantity: int | None = Field(default=None, gt=0, le=9999)
    idempotency_key: str | None = Field(default=None, max_length=64)  # 0.15.0：重试重放，不重复减库存

    @field_validator("idempotency_key", mode="before")
    @classmethod
    def _key(cls, value):
        if not isinstance(value, str):
            return value
        value = value.strip()
        if "\x00" in value:
            raise ValueError("幂等键含非法字符")
        return value or None  # 空白 key 视同未传，简化客户端分支

    @field_validator("memo")
    @classmethod
    def _strip_nonempty(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("摘要不能为空")
        return value

    @model_validator(mode="after")
    def _measurement_requires_category(self) -> "SaleCreateIn":
        # 填了出库计量就必须挂品类，否则静默只记收入、不减库存（对抗审查 0.11.0 修复）
        if self.category_id is None and (self.weight is not None or self.quantity is not None):
            raise ValueError("填写出库称重/数量时必须选择出库品类")
        return self


class SaleOut(BaseModel):
    id: int
    amount: Decimal
    memo: str
    method: str
    created_at: datetime

    @field_serializer("amount")
    def _serialize_amount(self, value: Decimal) -> str:
        return str(value)

    @field_serializer("created_at")
    def _serialize_created_at(self, value: datetime) -> str:
        return value.isoformat()


class InventoryItemOut(BaseModel):
    category_id: int
    name: str
    parent_name: str
    pricing_type: Literal["weight", "unit"]
    total_weight: Decimal  # 入库合计（按重品类），无则 0
    total_quantity: int  # 入库合计件数（按件品类），无则 0
    last_in_at: datetime

    @field_serializer("total_weight")
    def _serialize_weight(self, value: Decimal) -> str:
        return str(value)

    @field_serializer("last_in_at")
    def _serialize_last_in_at(self, value: datetime) -> str:
        return value.isoformat()


class InventoryFlowOut(BaseModel):
    id: int
    category_name: str
    direction: str  # "in" | "out"
    weight: Decimal | None
    quantity: int | None
    sale_id: int | None = None  # 0.15.0：卖货出库对账外键（管理端库存页可对账）
    note: str | None
    created_at: datetime

    @field_serializer("weight")
    def _serialize_weight(self, value: Decimal | None) -> str | None:
        return None if value is None else str(value)

    @field_serializer("created_at")
    def _serialize_created_at(self, value: datetime) -> str:
        return value.isoformat()


class InventoryOut(BaseModel):
    total_categories: int
    total_weight: Decimal  # 全部在库品类净结余
    total_quantity: int
    items: list[InventoryItemOut]
    recent: list[InventoryFlowOut]  # 出入库流水当前页（默认 20 条/页）
    recent_total: int = 0
    recent_page: int = 1
    recent_page_size: int = 20

    @field_serializer("total_weight")
    def _serialize_weight(self, value: Decimal) -> str:
        return str(value)


class TodaySettlementOut(BaseModel):
    count: int
    total: Decimal

    @field_serializer("total")
    def _serialize_total(self, value: Decimal) -> str:
        return str(value)
