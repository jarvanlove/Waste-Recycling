"""0.20.0 热查询索引：模型声明、落库校验、查询计划与迁移对称性。"""
import importlib.util
import json
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import inspect, text

from app.database import Base, engine
from app.models.entities import Category, InventoryFlow

EXPECTED_INDEXES = {
    ("settlements", "ix_settlements_created_at_id"): ["created_at", "id"],
    ("settlements", "ix_settlements_order_id_id"): ["order_id", "id"],
    ("sales", "ix_sales_created_at_id"): ["created_at", "id"],
    (
        "inventory_flows",
        "ix_inventory_flows_category_direction_created",
    ): ["category_id", "direction", "created_at", "id"],
    ("order_items", "ix_order_items_order_id"): ["order_id"],
    ("orders", "ix_orders_status_created_at_id"): ["status", "created_at", "id"],
    ("orders", "ix_orders_user_id_created_at_id"): ["user_id", "created_at", "id"],
}


def test_model_metadata_declares_seven_indexes():
    actual = {}
    for table in Base.metadata.tables.values():
        for idx in table.indexes:
            actual[(table.name, idx.name)] = [c.name for c in idx.columns]
    # 只锁定本切片新增的 7 个索引，避免后续给无关表加索引时误伤历史断言
    assert {k: v for k, v in actual.items() if k in EXPECTED_INDEXES} == EXPECTED_INDEXES


def test_no_redundant_single_column_category_index():
    """inventory_flows(category_id) 已被 (category_id, direction, created_at, id) 左前缀覆盖。"""
    for idx in Base.metadata.tables["inventory_flows"].indexes:
        assert [c.name for c in idx.columns] != ["category_id"]


def test_migrated_dev_db_has_indexes():
    inspector = inspect(engine)
    if "alembic_version" not in inspector.get_table_names():
        pytest.skip("开发库未应用 Alembic 迁移")
    for table, name in EXPECTED_INDEXES:
        actual_cols = next(
            (idx["column_names"] for idx in inspector.get_indexes(table) if idx["name"] == name),
            None,
        )
        assert actual_cols == EXPECTED_INDEXES[(table, name)], f"{table}.{name} 列序不符: {actual_cols}"


def _walk_plan(node):
    yield node
    for child in node.get("Plans", []):
        yield from _walk_plan(child)


def test_category_direction_desc_plan_uses_index_without_sort(db_connection):
    """品类+方向倒序分页应在默认规划器下直接反向扫描复合索引，整棵计划树无 Sort。"""
    parent = Category(id=9_100_000, name="测试索引大类", pricing_type="weight")
    db_connection.add(parent)
    db_connection.flush()
    category = Category(id=9_100_001, name="测试索引纸板", parent_id=parent.id, pricing_type="weight")
    db_connection.add(category)
    db_connection.flush()

    base = datetime(2026, 12, 1, 9, 0, 0)
    # 显式主键避免每次跑 pytest 推进共享开发库的 inventory_flows 序列
    for i in range(5000):
        db_connection.add(InventoryFlow(
            id=9_000_000 + i,
            category_id=category.id,
            direction="out" if i % 2 else "in",
            weight=Decimal("5.00"),
            note=f"bench-{i}",
            created_at=base + timedelta(minutes=i),
        ))
    db_connection.flush()
    db_connection.execute(text("ANALYZE inventory_flows"))

    stmt = text("""
        SELECT id, weight FROM inventory_flows
        WHERE category_id = :cid AND direction = 'out'
        ORDER BY created_at DESC, id DESC LIMIT 20 OFFSET 0
    """)
    payload = db_connection.execute(
        text("EXPLAIN (FORMAT JSON) " + stmt.text), {"cid": category.id}
    ).scalar()
    if isinstance(payload, str):
        payload = json.loads(payload)
    nodes = list(_walk_plan(payload[0]["Plan"]))
    assert not [n for n in nodes if n.get("Node Type") in ("Sort", "Incremental Sort")]
    scans = [
        n for n in nodes
        if n.get("Index Name") == "ix_inventory_flows_category_direction_created"
    ]
    assert scans, f"未命中目标复合索引: {json.dumps(payload[0]['Plan'])}"
    assert any(n.get("Scan Direction") == "Backward" for n in scans)


def test_migration_index_list_matches_model():
    migration_path = (
        Path(__file__).resolve().parents[1]
        / "alembic" / "versions" / "e6f7a8b9c0d1_hot_query_indexes.py"
    )
    spec = importlib.util.spec_from_file_location("hot_query_indexes", migration_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    from_migration = {(table, name): cols for name, table, cols in module.INDEXES}
    assert from_migration == EXPECTED_INDEXES
