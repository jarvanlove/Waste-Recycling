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
