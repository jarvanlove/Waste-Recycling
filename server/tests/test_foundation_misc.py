"""0.22.0 单位扩展、系统混装暂存品类守卫、赊账地基与迁移/模型一致性。"""
import os
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import Base, engine
from app.main import app
from app.models.entities import Category, CreditRecord, Order, Settlement
from temp_db import create_temp_db, drop_temp_db, _run

SERVER_ROOT = Path(__file__).resolve().parents[1]
ADMIN = {"X-Admin-Token": "test-admin-token"}
H = {"Authorization": "Bearer mock-foundation-misc-user"}


def _unit_leaf(db) -> Category:
    parent = Category(name="地基家电大类", pricing_type="unit")
    db.add(parent)
    db.flush()
    cat = Category(name="地基旧风扇", parent_id=parent.id, pricing_type="unit", unit="台")
    db.add(cat)
    db.flush()
    return cat


def test_category_unit_support_and_pricelist_sync(client, db_connection):
    parent = client.post("/api/categories", headers=ADMIN, json={"name": "地基单位大类"}).json()
    cat = client.post("/api/categories", headers=ADMIN, json={
        "name": "地基按件风扇", "parent_id": parent["id"], "pricing_type": "unit", "unit": "个",
    })
    assert cat.status_code == 200 and cat.json()["unit"] == "个", cat.text
    cid = cat.json()["id"]

    r = client.put("/api/prices/today", headers=ADMIN, json={"items": [{"category_id": cid, "unit_price": "15.50"}]})
    assert r.status_code == 200
    assert r.json()["effective_date"]
    row = next(i for i in r.json()["items"] if i["category_id"] == cid)
    assert row["unit"] == "个"
    today = client.get("/api/prices/today").json()
    assert next(i for i in today["items"] if i["category_id"] == cid)["unit"] == "个"

    # 改价重算 unit 不落回「台」；改 pricing_type 未显式给 unit 时回默认
    r2 = client.put("/api/categories/" + str(cid), headers=ADMIN, json={"unit": "件"})
    assert r2.status_code == 200 and r2.json()["unit"] == "件"

    # 称重品类固定 kg
    cat_w = client.post("/api/categories", headers=ADMIN, json={
        "name": "地基按重土豆", "parent_id": parent["id"], "pricing_type": "weight", "unit": "台",
    })
    assert cat_w.status_code == 200 and cat_w.json()["unit"] == "kg"



def test_mixed_staging_system_category_seeded_and_guarded(client, db_connection):
    rows = client.get("/api/categories", headers=ADMIN).json()["items"]
    staging = [r for r in rows if r["name"] == "混装暂存"]
    assert len(staging) == 1, "迁移必须种子一个系统「混装暂存」品类"
    s = staging[0]
    assert s["unit"] == "kg" and s["parent_id"] is not None

    # 价目定价列表不暴露虚拟混装暂存品类
    price_rows = client.get("/api/prices/categories", headers=ADMIN).json()["items"]
    assert all(r["name"] != "混装暂存" for r in price_rows)

    # 系统品类不可删、不可改名（防虚拟桶失效）
    assert client.delete(f"/api/categories/{s['id']}", headers=ADMIN).status_code == 422
    assert client.put(f"/api/categories/{s['id']}", headers=ADMIN, json={"name": "改个名"}).status_code == 422

    # 居民端不能按「混装暂存」下单（它不按价目卖给居民）
    resp = client.post("/api/orders", headers=H, json={
        "type": "dropoff", "items": [{"category_id": s["id"], "weight": "5"}],
    })
    assert resp.status_code in (404, 422)


def test_credit_settlement_records_debit_and_walkin_contact(client, db_connection):
    parent = Category(name="地基赊账大类", pricing_type="weight")
    db_connection.add(parent)
    db_connection.flush()
    cat = Category(name="地基废铜", parent_id=parent.id, pricing_type="weight", unit="kg")
    db_connection.add(cat)
    db_connection.flush()

    # 散客赊账必须给手机号才能归集欠款
    r_bad = client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": cat.id, "weight": "2", "unit_price": "50"}],
        "method": "credit",
    })
    assert r_bad.status_code == 422

    payload = {
        "items": [{"category_id": cat.id, "weight": "2", "unit_price": "50"}],
        "method": "credit", "contact_phone": "13511112222", "contact_name": "李叔",
        "idempotency_key": "credit-debit-foundation-001",
    }
    ok = client.post("/api/settlements", headers=ADMIN, json=payload)
    assert ok.status_code == 200 and ok.json()["amount"] == "100.00", ok.text
    # 幂等重放不重复记欠款
    again = client.post("/api/settlements", headers=ADMIN, json=payload)
    assert again.status_code == 200 and again.json()["order_id"] == ok.json()["order_id"]

    recs = db_connection.scalars(select(CreditRecord).where(CreditRecord.customer_key == "p:13511112222")).all()
    assert len(recs) == 1 and recs[0].kind == "debit" and str(recs[0].amount) == "100.00"
    order = db_connection.get(Order, ok.json()["order_id"])
    assert order.type == "walkin" and order.contact_phone == "13511112222" and order.contact_name == "李叔"


def test_wechat_login_does_not_leak_upstream_errmsg(client):
    import app.routers.auth as auth_mod
    orig_ex = auth_mod._exchange
    auth_mod._exchange = lambda a, s, c: {"errcode": 40029, "errmsg": "invalid code, rid:SECRET-RID"}
    prev = app.dependency_overrides.get(get_settings)
    from app.config import Settings
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url=str(engine.url), wechat_appid="test-appid", wechat_secret="test-secret", session_secret="sec",
    )
    try:
        resp = client.post("/api/auth/login", json={"code": "bad-code"})
        assert resp.status_code == 422
        assert "invalid code" not in resp.json()["detail"] and "SECRET-RID" not in resp.json()["detail"]
        assert "重试" in resp.json()["detail"]
    finally:
        auth_mod._exchange = orig_ex
        if prev is not None:
            app.dependency_overrides[get_settings] = prev


def test_model_columns_and_indexes_match_migrated_db():
    """模型声明的新表/新列/新索引必须和 Alembic 迁移落库完全一致。"""
    inspector = inspect(engine)
    for table in ("credit_records", "mixed_batches", "mixed_batch_items", "mixed_batch_sorts", "push_subscriptions", "notification_logs"):
        assert inspector.has_table(table), f"迁移缺表 {table}"
        meta_cols = {c.name for c in Base.metadata.tables[table].columns}
        db_cols = {c["name"] for c in inspector.get_columns(table)}
        assert meta_cols == db_cols, f"{table} 列不一致: meta={meta_cols - db_cols}, db={db_cols - meta_cols}"
        meta_idx = {i.name for i in Base.metadata.tables[table].indexes}
        db_idx = {i["name"] for i in inspector.get_indexes(table)}
        assert meta_idx <= db_idx, f"{table} 缺索引: {meta_idx - db_idx}"

    for table, cols in {
        "addresses": {"contact_name", "phone"},
        "orders": {"contact_name", "contact_phone", "remark", "slot_date", "verify_code",
                   "accepted_at", "done_at", "cancelled_at"},
        "categories": {"unit"},
        "settlements": {"gross_amount", "discount_amount", "remark", "voided_at", "void_reason"},
        "site_settings": {"admin_password_hash", "admin_pwd_ver"},
        "credit_records": {"voided_at"},
        "inventory_flows": {"mixed_batch_id"},
    }.items():
        db_cols = {c["name"] for c in inspector.get_columns(table)}
        assert cols <= db_cols, f"{table} 迁移缺列: {cols - db_cols}"


def test_foundation_migration_downgrade_one_then_upgrade_head():
    """手写迁移在全新临时库可 downgrade -1 再 upgrade head 往返，且数据种子不丢。"""
    saved_env = {k: os.environ.get(k) for k in ("TEMP_DB_URL", "TEMP_DB_OWNER_TOKEN", "TEMP_DB_OWNER_OID")}
    db_url = None
    eng = None
    failure = None
    try:
        db_url = create_temp_db("pytest", seed=False)
        owner_token = os.environ["TEMP_DB_OWNER_TOKEN"]
        owner_oid = int(os.environ["TEMP_DB_OWNER_OID"])
        eng = create_engine(db_url, connect_args={"connect_timeout": 10})
        alembic = [sys.executable, "-m", "alembic", "-c", str(SERVER_ROOT / "alembic.ini")]
        _run(alembic + ["downgrade", "-1"], db_url)
        with eng.connect() as conn:
            assert "voided_at" not in {c["name"] for c in inspect(conn).get_columns("settlements")}
            assert "admin_pwd_ver" not in {c["name"] for c in inspect(conn).get_columns("site_settings")}
            assert "mixed_batch_sorts" in inspect(conn).get_table_names()
        _run(alembic + ["downgrade", "-1"], db_url)
        with eng.connect() as conn:
            assert "mixed_batch_sorts" not in inspect(conn).get_table_names()
        _run(alembic + ["downgrade", "-1"], db_url)
        with eng.connect() as conn:
            assert "credit_records" not in inspect(conn).get_table_names()
        _run(alembic + ["upgrade", "head"], db_url)
        with eng.connect() as conn:
            names = inspect(conn).get_table_names()
            assert "credit_records" in names and "mixed_batches" in names and "mixed_batch_sorts" in names
            assert conn.execute(text("SELECT count(*) FROM categories WHERE name='混装暂存'")).scalar() == 1
    except BaseException as exc:
        failure = exc
        raise
    finally:
        if eng is not None:
            eng.dispose()
        from temp_db import ProcessTreeCleanupError
        try:
            if db_url is not None and not isinstance(failure, ProcessTreeCleanupError):
                drop_temp_db(db_url, owner_token, owner_oid)
        finally:
            for k, v in saved_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
