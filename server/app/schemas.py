from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_serializer, field_validator, model_validator

from app.constants import PHONE_RE


def _check_phone_or_none(value: str | None) -> str | None:
    if value is None:
        return None
    v = value.strip().replace(" ", "")
    if not v:
        return ""
    if not PHONE_RE.fullmatch(v):
        raise ValueError("手机号格式不正确，请填写 11 位手机号")
    return v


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
    effective_date: str | None = None  # 当前实际生效价目的日期（今日改过=今天，未改=沿用最近价目日期）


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
    slot_date: str | None = None  # YYYY-MM-DD；给出时按真实日期+固定时段档校验且必须未过
    address: str | None = None
    contact_name: str | None = Field(default=None, max_length=32)
    contact_phone: str | None = Field(default=None, max_length=20)
    remark: str = Field(default="", max_length=200)
    estimate_pending: bool = False  # 免估重看货单：允许按重品类缺省 weight，现场实称
    items: list[OrderItemIn]

    @field_validator("contact_phone")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        return _check_phone_or_none(v)

    @field_validator("contact_name", "remark")
    @classmethod
    def _strip_text(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if "\x00" in v:
            raise ValueError("含非法字符")
        return v

    @field_validator("slot_date")
    @classmethod
    def _slot_date_fmt(cls, v: str | None) -> str | None:
        if v is None:
            return None
        from datetime import date as _date
        v = v.strip()
        try:
            d = _date.fromisoformat(v)
        except ValueError:
            raise ValueError("预约日期格式应为 YYYY-MM-DD")
        if d.isoformat() != v:
            raise ValueError("预约日期格式应为 YYYY-MM-DD")
        return v

    @model_validator(mode="after")
    def _check(self) -> "OrderCreateIn":
        if not self.items:
            raise ValueError("订单至少需要一条明细")
        ids = [item.category_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("同一品类不允许重复")
        if self.contact_phone == "":
            self.contact_phone = None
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


class _OrderExtraOut(BaseModel):
    slot_date: str | None = None
    verify_code: str | None = None
    contact_name: str = ""
    contact_phone: str = ""
    remark: str = ""
    accepted_at: datetime | None = None
    done_at: datetime | None = None
    cancelled_at: datetime | None = None
    discount_amount: Decimal | None = None
    estimate_pending: bool = False  # 明细含未填估重的按重品类
    settlement_id: int | None = None  # 当前有效（未红冲）结算单 id

    @field_serializer("accepted_at", "done_at", "cancelled_at")
    def _serialize_ts(self, value: datetime | None) -> str | None:
        return value.isoformat() if value is not None else None

    @field_serializer("discount_amount")
    def _serialize_disc(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None


class OrderOut(_OrderExtraOut):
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
    settled_at: datetime | None = None
    gross_amount: Decimal | None = None

    @field_serializer("created_at")
    def _serialize_created_at(self, value: datetime) -> str:
        return value.isoformat()

    @field_serializer("settled_at")
    def _serialize_settled_at(self, value: datetime | None) -> str | None:
        return value.isoformat() if value is not None else None

    @field_serializer("total_estimated", "settled_amount", "gross_amount")
    def _serialize_total(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None


class OrdersOut(BaseModel):
    items: list[OrderOut]
    total: int | None = None
    page: int | None = None
    page_size: int | None = None


class BoardOrderOut(_OrderExtraOut):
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
    settle_method: str | None = None
    settled_at: datetime | None = None
    items: list[OrderItemOut]

    @field_serializer("created_at")
    def _serialize_created_at(self, value: datetime) -> str:
        return value.isoformat()

    @field_serializer("settled_at")
    def _serialize_settled_at(self, value: datetime | None) -> str | None:
        return value.isoformat() if value is not None else None

    @field_serializer("total_estimated", "settled_amount")
    def _serialize_total(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None


class AdminOrdersOut(BaseModel):
    items: list[BoardOrderOut]
    total: int
    page: int
    page_size: int


class SlotUpdateIn(BaseModel):
    time_slot: str | None = None
    slot_date: str | None = None

    @model_validator(mode="after")
    def _at_least_slot(self) -> "SlotUpdateIn":
        if self.time_slot is not None:
            self.time_slot = self.time_slot.strip()
            if not self.time_slot:
                raise ValueError("时段不能为空")
        if self.slot_date is not None:
            self.slot_date = self.slot_date.strip()
            from datetime import date as _date
            try:
                d = _date.fromisoformat(self.slot_date)
                if d.isoformat() != self.slot_date:
                    raise ValueError("预约日期格式应为 YYYY-MM-DD")
            except ValueError:
                raise ValueError("预约日期格式应为 YYYY-MM-DD")
        if self.time_slot is None and self.slot_date is None:
            raise ValueError("至少提供时段或预约日期")
        return self


class BoardOut(BaseModel):
    pending: list[BoardOrderOut]
    accepted: list[BoardOrderOut]
    done_today: list[BoardOrderOut]
    today_settled_count: int
    today_settled_total: Decimal

    @field_serializer("today_settled_total")
    def _serialize_total(self, value: Decimal) -> str:
        return str(value)


class SettleItemIn(BaseModel):
    category_id: int
    weight: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    quantity: int | None = Field(default=None, gt=0, le=9999)
    # 站长手改单价（不写价目表）；不填则取当前价目
    unit_price: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)


class SettlementCreateIn(BaseModel):
    order_id: int | None = None  # None=到店散客开单；给出=上门单称重完成
    items: list[SettleItemIn]
    method: Literal["wechat_transfer", "cash", "credit"]
    discount_amount: Decimal = Field(default=Decimal("0"), ge=0, max_digits=10, decimal_places=2)
    remark: str | None = Field(default=None, max_length=200)
    contact_name: str | None = Field(default=None, max_length=32)
    contact_phone: str | None = Field(default=None, max_length=20)
    idempotency_key: str | None = Field(default=None, max_length=64)

    @field_validator("contact_phone")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        return _check_phone_or_none(v)

    @field_validator("remark", "contact_name", mode="before")
    @classmethod
    def _clean_opt_text(cls, value):
        if isinstance(value, str):
            if "\x00" in value:
                raise ValueError("含非法字符")
            return value.strip() or None
        return value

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
        if self.contact_phone == "":
            self.contact_phone = None
        return self


class SettlementOut(BaseModel):
    id: int
    order_id: int
    order_no: str
    amount: Decimal
    method: str
    gross_amount: Decimal | None = None
    discount_amount: Decimal | None = None

    @field_serializer("amount", "gross_amount", "discount_amount")
    def _serialize_amount(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None


class SettlementVoidIn(BaseModel):
    reason: str = Field(min_length=2, max_length=120)

    @field_validator("reason", mode="before")
    @classmethod
    def _reason_strip(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if "\x00" in value:
                raise ValueError("原因含非法字符")
            return value
        return value


class SettlementVoidOut(BaseModel):
    settlement_id: int
    voided_at: datetime
    order_id: int
    order_status: str
    amount: Decimal

    @field_serializer("voided_at")
    def _void_ts(self, value: datetime) -> str:
        return value.isoformat()

    @field_serializer("amount")
    def _void_amt(self, value: Decimal) -> str:
        return str(value)


class LedgerRow(BaseModel):
    created_at: datetime
    kind: Literal["expense", "income", "repay"]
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
    month_net: Decimal  # 本月收入 − 收购支出（含赊账账面口径），可为负
    rows: list[LedgerRow]
    week: list[WeekPoint]
    total: int = 0
    page: int = 1
    page_size: int = 20
    # 0.25.0 现金/赊账/还款口径拆分：month_paid=本月已付（现金+微信），month_credit=其中赊账挂账
    month_paid: Decimal = Decimal("0")
    month_credit: Decimal = Decimal("0")
    today_credit: Decimal = Decimal("0")
    month_repay: Decimal = Decimal("0")  # 还款销账（独立 kind，不计入 income 也不重复计 expense）
    month_income: Decimal = Decimal("0")  # 本月卖货收入
    month_cash_net: Decimal = Decimal("0")  # 现金净结余 = 卖货收入 - 收购已付 + 本月已收还款

    @field_serializer("today_expense", "today_income", "month_net", "month_paid", "month_credit", "today_credit", "month_repay", "month_income", "month_cash_net")
    def _serialize_amount(self, value: Decimal) -> str:
        return str(value)


class AddressIn(BaseModel):
    tag: str = Field(max_length=8)
    text: str = Field(max_length=120)
    contact: str = Field(default="", max_length=40)
    contact_name: str | None = Field(default=None, max_length=32)
    phone: str | None = Field(default=None, max_length=20)

    @field_validator("tag", "text")
    @classmethod
    def _strip_nonempty(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("地址信息不能为空")
        if "\x00" in value:
            raise ValueError("地址信息含非法字符")
        return value

    @field_validator("contact", "contact_name", mode="before")
    @classmethod
    def _strip_opt_contact(cls, value):
        if value is None:
            return None if isinstance(value, type(None)) else value
        if not isinstance(value, str):
            return value
        if "\x00" in value:
            raise ValueError("地址信息含非法字符")
        return value.strip()

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        return _check_phone_or_none(v)

    @model_validator(mode="after")
    def _contact_or_parts(self) -> "AddressIn":
        if not (self.contact or self.contact_name or self.phone):
            raise ValueError("联系人或手机号至少填一项")
        return self


class AddressOut(BaseModel):
    id: int
    tag: str
    text: str
    contact: str
    contact_name: str = ""
    phone: str = ""


class AddressesOut(BaseModel):
    items: list[AddressOut]


class ProfileIn(BaseModel):
    nickname: str | None = Field(default=None, max_length=32)
    phone: str | None = Field(default=None, max_length=20)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        v = _check_phone_or_none(v)
        return v or None

    @field_validator("nickname", mode="before")
    @classmethod
    def _nick(cls, v):
        if isinstance(v, str):
            v = v.strip()
            if "\x00" in v:
                raise ValueError("昵称含非法字符")
            return v or None
        return v


class ProfileOut(BaseModel):
    id: int
    nickname: str | None
    phone: str | None


class SiteOut(BaseModel):
    name: str
    hours: str
    addr: str
    phone: str
    # 公开下发已配置的订阅消息模板 ID（空字符串=未启用，前端不弹授权框）
    wechat_tpl_accept: str = ""
    wechat_tpl_reslot: str = ""
    wechat_tpl_done: str = ""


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
    unit: str = "kg"
    is_system: bool = False


class CategoriesTreeOut(BaseModel):
    items: list[CategoryOut]


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=20)
    parent_id: int | None = None
    pricing_type: Literal["weight", "unit"] = "weight"
    unit: str | None = Field(default=None, max_length=4)

    @field_validator("name", mode="before")
    @classmethod
    def _strip_and_reject_nul(cls, value: str) -> str:
        if not isinstance(value, str):
            return value
        value = value.strip()
        if "\x00" in value:
            raise ValueError("品类名含非法字符")
        return value

    @field_validator("unit", mode="before")
    @classmethod
    def _unit_clean(cls, value):
        if value is None:
            return None
        if isinstance(value, str):
            value = value.strip()
            if "\x00" in value or not value:
                return None if not value else None
            return value
        return value


class CategoryUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=20)
    pricing_type: Literal["weight", "unit"] | None = None
    unit: str | None = Field(default=None, max_length=4)

    @field_validator("name", mode="before")
    @classmethod
    def _strip_and_reject_nul(cls, value: str | None) -> str | None:
        if value is None or not isinstance(value, str):
            return value
        value = value.strip()
        if "\x00" in value:
            raise ValueError("品类名含非法字符")
        return value

    @field_validator("unit", mode="before")
    @classmethod
    def _unit_clean(cls, value):
        if value is None:
            return None
        if isinstance(value, str):
            value = value.strip()
            if "\x00" in value or not value:
                raise ValueError("计价单位需为 1–4 个字符")
            return value
        return value

    @model_validator(mode="after")
    def _at_least_one_field(self):
        if self.name is None and self.pricing_type is None and self.unit is None:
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


# ---------- 0.25.0 赊账欠款 ----------


class CreditRepayIn(BaseModel):
    customer_key: str = Field(min_length=3, max_length=40)
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    method: Literal["cash", "wechat_transfer"]
    memo: str | None = Field(default=None, max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=64)

    @field_validator("customer_key")
    @classmethod
    def _ck(cls, value: str) -> str:
        value = value.strip()
        if not (value.startswith("u:") or value.startswith("p:")) or "\x00" in value:
            raise ValueError("customer_key 格式不正确")
        return value

    @field_validator("memo", mode="before")
    @classmethod
    def _clean_memo(cls, value):
        if isinstance(value, str):
            if "\x00" in value:
                raise ValueError("备注含非法字符")
            return value.strip() or None
        return value

    @field_validator("idempotency_key", mode="before")
    @classmethod
    def _key(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                return None
            if len(value) > 64 or "\x00" in value:
                raise ValueError("幂等键不合法")
        return value


class CreditRecordOut(BaseModel):
    id: int
    kind: str  # debit | credit
    amount: Decimal
    balance_after: Decimal
    memo: str | None
    settlement_id: int | None
    created_at: datetime

    @field_serializer("amount", "balance_after")
    def _amt(self, value: Decimal) -> str:
        return str(value)

    @field_serializer("created_at")
    def _dt(self, value: datetime) -> str:
        return value.isoformat()


class CreditCustomerOut(BaseModel):
    customer_key: str
    customer_name: str
    phone: str
    balance: Decimal
    last_debit_at: datetime | None

    @field_serializer("balance")
    def _bal(self, value: Decimal) -> str:
        return str(value)

    @field_serializer("last_debit_at")
    def _dt(self, value: datetime | None) -> str | None:
        return value.isoformat() if value else None


class CreditListOut(BaseModel):
    items: list[CreditCustomerOut]
    total_balance: Decimal
    customer_count: int
    month_repaid: Decimal = Decimal("0")  # 本月已收还款销账合计

    @field_serializer("total_balance", "month_repaid")
    def _tot(self, value: Decimal) -> str:
        return str(value)


class CreditDetailOut(BaseModel):
    customer_key: str
    customer_name: str
    phone: str
    balance: Decimal
    records: list[CreditRecordOut]

    @field_serializer("balance")
    def _bal(self, value: Decimal) -> str:
        return str(value)


# ---------- 0.25.0 混装一口价收购与拆包 ----------


class MixedBatchCreateIn(BaseModel):
    total_weight: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    gross_amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    discount_amount: Decimal = Field(default=Decimal("0"), ge=0, max_digits=10, decimal_places=2)
    method: Literal["cash", "wechat_transfer", "credit"] = "cash"
    contact_name: str | None = Field(default=None, max_length=32)
    contact_phone: str | None = Field(default=None, max_length=20)
    memo: str | None = Field(default=None, max_length=200)
    idempotency_key: str | None = Field(default=None, max_length=64)

    @field_validator("contact_phone")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        return _check_phone_or_none(v)

    @field_validator("contact_name", "memo", mode="before")
    @classmethod
    def _clean_text(cls, v):
        if isinstance(v, str):
            if "\x00" in v:
                raise ValueError("含非法字符")
            return v.strip() or None
        return v

    @field_validator("idempotency_key", mode="before")
    @classmethod
    def _key(cls, v):
        if isinstance(v, str):
            v = v.strip()
            if not v:
                return None
            if len(v) > 64 or "\x00" in v:
                raise ValueError("幂等键不合法")
        return v


class MixedSortItemIn(BaseModel):
    category_id: int
    weight: Decimal = Field(gt=0, max_digits=10, decimal_places=2)


class MixedSortIn(BaseModel):
    items: list[MixedSortItemIn] = Field(min_length=1, max_length=50)
    close_remaining: bool = False  # True 时尾差 ≤0.5kg 按分拣损耗完结
    idempotency_key: str | None = Field(default=None, max_length=64)

    @field_validator("idempotency_key", mode="before")
    @classmethod
    def _key(cls, v):
        if isinstance(v, str):
            v = v.strip()
            if not v:
                return None
            if len(v) > 64 or "\x00" in v:
                raise ValueError("幂等键不合法")
        return v


class MixedSortRecordOut(BaseModel):
    category_id: int
    category_name: str
    weight: Decimal
    created_at: datetime

    @field_serializer("weight")
    def _w(self, value: Decimal) -> str:
        return str(value)

    @field_serializer("created_at")
    def _dt(self, value: datetime) -> str:
        return value.isoformat()


class MixedBatchOut(BaseModel):
    id: int
    batch_no: str
    order_id: int | None
    gross_amount: Decimal
    discount_amount: Decimal
    amount: Decimal
    method: str
    total_weight: Decimal
    remaining_weight: Decimal
    sorted_weight: Decimal
    loss_weight: Decimal
    status: str
    contact_name: str = ""
    contact_phone: str = ""
    memo: str | None = None
    created_at: datetime
    items: list[MixedSortRecordOut] = []

    @field_serializer("gross_amount", "discount_amount", "amount", "total_weight", "remaining_weight",
                      "sorted_weight", "loss_weight")
    def _d(self, value: Decimal) -> str:
        return str(value)

    @field_serializer("created_at")
    def _dt(self, value: datetime) -> str:
        return value.isoformat()


class MixedBatchListOut(BaseModel):
    items: list[MixedBatchOut]
    total: int
    open_count: int


class NotifySubscribeIn(BaseModel):
    results: dict[str, str] = Field(default_factory=dict, max_length=20)
