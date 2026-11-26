from decimal import Decimal

import pytest
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.database import Base, engine
import app.models  # noqa: F401 注册元数据，create_all 前必须导入


@pytest.fixture(scope="module")
def tables():
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


def test_tables_created(tables):
    names = set(inspect(engine).get_table_names())
    expected = {
        "users",
        "categories",
        "price_lists",
        "price_items",
        "orders",
        "order_items",
        "settlements",
        "inventory_flows",
        "agent_sessions",
        "agent_messages",
    }
    assert expected <= names


def test_decimal_precision(tables):
    from app.models.entities import Category, PriceItem, PriceList

    db = Session(engine)
    try:
        category = Category(name="纸板", pricing_type="weight")
        price_list = PriceList(effective_date="2026-11-26")
        db.add_all([category, price_list])
        db.flush()
        item = PriceItem(
            price_list_id=price_list.id,
            category_id=category.id,
            unit_price=Decimal("1.20"),
            unit="kg",
        )
        db.add(item)
        db.flush()
        db.refresh(item)
        assert item.unit_price == Decimal("1.20")
    finally:
        db.rollback()
        db.close()


def test_order_user_nullable(tables):
    from app.models.entities import Order

    db = Session(engine)
    try:
        order = Order(type="dropoff", status="done", user_id=None)
        db.add(order)
        db.flush()
        assert order.id is not None
    finally:
        db.rollback()
        db.close()
