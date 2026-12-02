from decimal import Decimal

from pydantic import BaseModel, field_serializer


class PriceItemOut(BaseModel):
    category_id: int
    category_name: str
    parent_name: str | None
    pricing_type: str
    unit_price: Decimal
    unit: str

    @field_serializer("unit_price")
    def _serialize_price(self, value: Decimal) -> str:
        return str(value)


class TodayPricesOut(BaseModel):
    date: str
    items: list[PriceItemOut]


class CategoryPriceRow(BaseModel):
    category_id: int
    name: str
    parent_name: str | None
    pricing_type: str
    unit_price: Decimal | None
    unit: str | None

    @field_serializer("unit_price")
    def _serialize_price(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None


class CategoriesOut(BaseModel):
    items: list[CategoryPriceRow]


class PriceUpdateItem(BaseModel):
    category_id: int
    unit_price: Decimal


class PriceUpdateIn(BaseModel):
    items: list[PriceUpdateItem]


class PriceChangeOut(BaseModel):
    old_price: Decimal
    new_price: Decimal
    changed_at: str

    @field_serializer("old_price", "new_price")
    def _serialize_price(self, value: Decimal) -> str:
        return str(value)


class PriceChangesOut(BaseModel):
    items: list[PriceChangeOut]
