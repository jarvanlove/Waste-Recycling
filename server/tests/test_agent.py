from datetime import date
from decimal import Decimal

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.agent.client import ChatClient
from app.agent.tools import TOOL_SPECS
from app.models.entities import Category, PriceChangeLog, PriceItem, PriceList

USER = {"X-Openid": "test-openid-agent"}


def _clear(db: Session) -> None:
    # 不删 Category/Order 等：开发库订单引用品类，FK 会炸（沿用 test_ledger._clear 先例）
    db.execute(delete(PriceChangeLog))
    db.execute(delete(PriceItem))
    db.execute(delete(PriceList))
    db.flush()


def _seed_today(db: Session, rows: list[tuple[str, str, str, str]]) -> None:
    """rows: (parent_name, category_name, pricing_type, unit_price)"""
    price_list = PriceList(effective_date=date.today().isoformat())
    db.add(price_list)
    db.flush()
    parents: dict[str, Category] = {}
    for parent_name, name, pricing_type, price in rows:
        if parent_name not in parents:
            parents[parent_name] = Category(name=parent_name, pricing_type=pricing_type)
            db.add(parents[parent_name])
            db.flush()
        cat = Category(name=name, parent_id=parents[parent_name].id, pricing_type=pricing_type)
        db.add(cat)
        db.flush()
        db.add(PriceItem(price_list_id=price_list.id, category_id=cat.id,
                         unit_price=Decimal(price), unit="台" if pricing_type == "unit" else "kg"))
        db.flush()


_DEFAULT_ROWS = [
    ("纸类", "黄板纸（纸皮）", "weight", "1.20"),
    ("金属", "废铁", "weight", "1.50"),
    ("家电", "旧空调", "unit", "150.00"),
]


def test_tool_specs_shape():
    assert len(TOOL_SPECS) == 2
    names = set()
    for spec in TOOL_SPECS:
        assert spec["type"] == "function"
        names.add(spec["function"]["name"])
        assert spec["function"]["parameters"]["type"] == "object"
    assert names == {"get_today_prices", "get_order"}


def test_client_init():
    client = ChatClient(base_url="https://x", api_key="k", model="m")
    assert client.base_url == "https://x"
    assert client.api_key == "k"
    assert client.model == "m"


def test_chat_matches_alias_and_prices(client, db_connection):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS)
    resp = client.post("/api/agent/chat", headers=USER, json={"message": "纸皮多少钱"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "黄板纸（纸皮）" in body["reply"]
    assert "¥1.20/kg" in body["reply"]
    assert "以实际称重日价为准" in body["reply"]
    assert body["card"] is None, "称重品类不出卡片"


def test_chat_multi_hit_joins_lines(client, db_connection):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS)
    body = client.post("/api/agent/chat", headers=USER, json={"message": "纸皮和旧空调多少钱"}).json()
    assert "黄板纸（纸皮）" in body["reply"]
    assert "旧空调" in body["reply"]
    assert "\n" in body["reply"]


def test_chat_unit_item_returns_card(client, db_connection):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS)
    body = client.post("/api/agent/chat", headers=USER, json={"message": "旧空调多少钱"}).json()
    card = body["card"]
    assert card is not None
    assert card["category_name"] == "旧空调"
    assert card["quantity"] == 1
    assert "150.00" in card["price_text"]


def test_chat_parses_chinese_qty(client, db_connection):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS)
    body = client.post("/api/agent/chat", headers=USER, json={"message": "旧空调两台多少钱"}).json()
    assert body["card"]["quantity"] == 2
    assert "300.00" in body["card"]["price_text"]


def test_chat_no_hit_fallback_lists_parents(client, db_connection):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS)
    body = client.post("/api/agent/chat", headers=USER, json={"message": "你们收不收旧轮胎"}).json()
    assert "拿不准" in body["reply"]
    for parent in ["纸类", "金属", "家电"]:
        assert parent in body["reply"]
    assert body["card"] is None


def test_chat_no_pricelist_today(client, db_connection):
    _clear(db_connection)
    body = client.post("/api/agent/chat", headers=USER, json={"message": "纸皮多少钱"}).json()
    assert "价目还没更新" in body["reply"]
    assert body["card"] is None


def test_chat_requires_auth_and_length(client, db_connection):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS)
    assert client.post("/api/agent/chat", json={"message": "纸皮"}).status_code == 401
    assert client.post("/api/agent/chat", headers=USER, json={"message": "字" * 201}).status_code == 422
