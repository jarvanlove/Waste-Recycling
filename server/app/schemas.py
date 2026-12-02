from decimal import Decimal

from pydantic import BaseModel, Field, field_serializer, model_validator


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
