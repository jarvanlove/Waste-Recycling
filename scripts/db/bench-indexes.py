#!/usr/bin/env python3
"""0.20.0 热查询索引基准：在一次性临时库上对比迁移前后的 EXPLAIN (ANALYZE, BUFFERS)。

用法（仓库根目录）：
    server/.venv/Scripts/python.exe scripts/db/bench-indexes.py [--keep-db]

隔离保证：只创建/销毁 waste_recycling_bench_<pid> 临时库（剥离连接串中的 dbname 查询参数，
并在灌数前断言 current_database()），绝不改动开发库数据或 .env 配置。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVER_DIR = REPO_ROOT / "server"
sys.path.insert(0, str(SERVER_DIR))

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from app.config import get_settings  # noqa: E402

PRE_INDEX_REV = "d5e6f7a8b9c0"
POST_INDEX_REV = "e6f7a8b9c0d1"
# 固定基准时钟：造数与查询窗口共用同一锚点，保证隔天/跨月重跑测量的是同等工作量
BENCH_NOW = datetime(2026, 12, 14, 12, 0, 0)
TODAY_START = BENCH_NOW.replace(hour=0, minute=0, second=0)
MONTH_START = TODAY_START.replace(day=1)
DAY_30_AGO = BENCH_NOW - timedelta(days=30)
BENCH_CATEGORY_ID = 12  # 种子公式下含 7,500 条流水（其中 2,500 条出库）


def run_alembic(db_url: str, revision: str) -> None:
    env = dict(os.environ, DATABASE_URL=db_url, PYTHONIOENCODING="utf-8")
    env.pop("ALEMBIC_CONFIG", None)  # 防止外部环境变量把迁移指向部署库配置
    proc = subprocess.run(
        [str(SERVER_DIR / ".venv" / "Scripts" / "alembic.exe"), "-c", str(SERVER_DIR / "alembic.ini"), "upgrade", revision],
        cwd=SERVER_DIR,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    if proc.returncode != 0:
        # 不回显 stderr：连接串诊断可能含空格/%40/空用户等变体凭据，仅报 revision 与退出码
        raise RuntimeError(
            f"alembic upgrade {revision} 失败 (rc={proc.returncode})；"
            f"请手动在 server/ 下执行 alembic upgrade {revision} 查看原因"
        )


def seed_synthetic(conn) -> None:
    """集合式灌入约 29 万行合成业务数据（16 个叶子品类、30k 订单、40k 结算/卖货、120k 流水）。"""
    conn.execute(text("""
        INSERT INTO categories (id, name, parent_id, pricing_type, sort)
        SELECT 1, '废纸', NULL::int, 'weight', 1
        UNION ALL SELECT 2, '金属', NULL::int, 'weight', 2
        UNION ALL SELECT 3, '家电', NULL::int, 'unit', 3
    """))
    conn.execute(text("""
        INSERT INTO categories (id, name, parent_id, pricing_type, sort)
        SELECT 10 + g, '品类' || g, 1 + (g % 3), CASE WHEN g % 4 = 0 THEN 'unit' ELSE 'weight' END, g
        FROM generate_series(1, 16) AS g
    """))
    conn.execute(text("""
        INSERT INTO users (id, openid, nickname)
        SELECT g, 'bench-openid-' || g, '用户' || g FROM generate_series(1, 5000) AS g
    """))
    conn.execute(text("""
        INSERT INTO orders (id, order_no, type, status, user_id, address, time_slot, created_at)
        SELECT g,
               'R20261214-' || g,
               CASE WHEN g % 2 = 0 THEN 'pickup' ELSE 'dropoff' END,
               CASE g % 10 WHEN 0 THEN 'pending' WHEN 1 THEN 'accepted' WHEN 2 THEN 'cancelled' ELSE 'done' END,
               CASE WHEN g % 100 = 0 THEN 1 WHEN g % 5 = 0 THEN NULL ELSE 1 + (g % 5000) END,
               '青山区 建设一路 ' || (g % 200) || ' 号',
               '09:00-11:00',
               TIMESTAMP '2024-12-14 08:00:00' + (g || ' minutes')::interval
        FROM generate_series(1, 30000) AS g
    """))
    # 品类 10+g 中 g%4=0（即品类 14/18/22/26）按件，其余按重；流水 g 的品类为 10+(1+g%16)，故 g%4=3 对应按件
    conn.execute(text("""
        INSERT INTO order_items (order_id, category_id, pricing_type, weight, quantity, unit_price, amount)
        SELECT 1 + (g % 30000), 10 + (1 + (g % 16)),
               CASE WHEN (g % 4) = 3 THEN 'unit' ELSE 'weight' END,
               CASE WHEN (g % 4) = 3 THEN NULL ELSE (1 + (g % 50))::numeric(10,2) END,
               CASE WHEN (g % 4) = 3 THEN 1 + (g % 5) ELSE NULL END,
               1.50, 15.00
        FROM generate_series(1, 60000) AS g
    """))
    # 近期数据散布在最近 14 天，让月度日聚合产生多个日期桶
    conn.execute(text(f"""
        INSERT INTO settlements (order_id, method, amount, created_at)
        SELECT CASE WHEN g <= 2 THEN 900 WHEN g % 5 = 0 THEN NULL ELSE 1 + (g % 30000) END,
               CASE WHEN g % 2 = 0 THEN 'cash' ELSE 'wechat_transfer' END,
               (5 + (g % 200))::numeric(10,2),
               CASE WHEN g <= 3000
                    THEN TIMESTAMP '{TODAY_START}' - ((g % 14) || ' days')::interval + ((g * 8) || ' seconds')::interval
                    ELSE TIMESTAMP '2024-12-14 08:00:00' + (g || ' minutes')::interval END
        FROM generate_series(1, 40000) AS g
    """))
    conn.execute(text(f"""
        INSERT INTO sales (amount, memo, method, created_at)
        SELECT (100 + (g % 3000))::numeric(10,2), '下游打包站 ' || g,
               CASE WHEN g % 2 = 0 THEN 'cash' ELSE 'wechat_transfer' END,
               CASE WHEN g <= 1500
                    THEN TIMESTAMP '{TODAY_START}' - ((g % 14) || ' days')::interval + ((g * 15) || ' seconds')::interval
                    ELSE TIMESTAMP '2024-12-14 08:00:00' + (g || ' minutes')::interval END
        FROM generate_series(1, 40000) AS g
    """))
    conn.execute(text(f"""
        INSERT INTO inventory_flows (category_id, direction, weight, quantity, settlement_id, sale_id, note, created_at)
        SELECT 10 + (1 + (g % 16)),
               CASE WHEN g % 3 = 0 THEN 'out' ELSE 'in' END,
               CASE WHEN (g % 4) = 3 THEN NULL ELSE (1 + (g % 40))::numeric(10,2) END,
               CASE WHEN (g % 4) = 3 THEN 1 + (g % 4) ELSE NULL END,
               CASE WHEN g % 3 <> 0 THEN 1 + (g % 40000) ELSE NULL END,
               CASE WHEN g % 3 = 0 THEN 1 + (g % 40000) ELSE NULL END,
               'bench flow ' || g,
               CASE WHEN g <= 6000
                    THEN TIMESTAMP '{TODAY_START}' - ((g % 14) || ' days')::interval + ((g * 4) || ' seconds')::interval
                    ELSE TIMESTAMP '2024-12-14 08:00:00' + (g || ' minutes')::interval END
        FROM generate_series(1, 120000) AS g
    """))
    for table in ("categories", "users", "orders", "order_items", "settlements", "sales", "inventory_flows"):
        conn.execute(text(
            f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), (SELECT max(id) FROM {table}))"
        ))
    for table in ("categories", "users", "orders", "order_items", "settlements", "sales", "inventory_flows"):
        conn.execute(text(f"ANALYZE {table}"))


def verify_workload(conn) -> None:
    """计时前核对各基准窗口命中预期行数，杜绝空查询/空窗口虚报性能（显式异常，不受 -O 影响）。"""
    checks = {
        "品类12全部流水": (
            "SELECT count(*) FROM inventory_flows WHERE category_id = :cid",
            {"cid": BENCH_CATEGORY_ID}, 7500,
        ),
        "品类12出库流水": (
            "SELECT count(*) FROM inventory_flows WHERE category_id = :cid AND direction = 'out'",
            {"cid": BENCH_CATEGORY_ID}, 2500,
        ),
        "今日结算": (
            "SELECT count(*) FROM settlements WHERE created_at >= :floor",
            {"floor": TODAY_START}, 214,
        ),
        "近30天结算": (
            "SELECT count(*) FROM settlements WHERE created_at >= :since",
            {"since": DAY_30_AGO}, 3000,
        ),
        "近30天卖货": (
            "SELECT count(*) FROM sales WHERE created_at >= :since",
            {"since": DAY_30_AGO}, 1500,
        ),
        "本月结算日期桶": (
            "SELECT count(DISTINCT date_trunc('day', created_at)) FROM settlements WHERE created_at >= :floor",
            {"floor": MONTH_START}, 14,
        ),
        "进行中订单": (
            "SELECT count(*) FROM orders WHERE status IN ('pending', 'accepted')", {}, 6000,
        ),
        "用户1订单(>20)": (
            "SELECT count(*) FROM orders WHERE user_id = 1", {}, 300,
        ),
        "订单900结算(>=2)": (
            "SELECT count(*) FROM settlements WHERE order_id = 900", {}, 4,
        ),
    }
    for label, (sql, params, expected) in checks.items():
        value = conn.execute(text(sql), params).scalar_one()
        if value != expected:
            raise RuntimeError(f"基准工作量不符 [{label}]: 期望 {expected}，实际 {value}")


def build_queries() -> list[tuple[str, str, dict]]:
    oids = [f":o{i}" for i in range(20)]
    order_params = {f"o{i}": 29900 + i for i in range(20)}
    return [
        ("ledger_daily_settlements", """
            SELECT date_trunc('day', created_at), coalesce(sum(amount), 0)
            FROM settlements WHERE created_at >= :floor AND created_at < :upper GROUP BY 1
        """, {"floor": MONTH_START, "upper": TODAY_START + timedelta(days=1)}),
        ("ledger_daily_sales", """
            SELECT date_trunc('day', created_at), coalesce(sum(amount), 0)
            FROM sales WHERE created_at >= :floor AND created_at < :upper GROUP BY 1
        """, {"floor": MONTH_START, "upper": TODAY_START + timedelta(days=1)}),
        ("settlements_today_summary", """
            SELECT count(id), coalesce(sum(amount), 0)
            FROM settlements WHERE created_at >= :today_start AND created_at < :tomorrow
        """, {"today_start": TODAY_START, "tomorrow": TODAY_START + timedelta(days=1)}),
        ("ledger_union_page_30d", """
            SELECT * FROM (
                SELECT id AS ref_id, created_at, 'expense' AS kind, amount FROM settlements WHERE created_at >= :since
                UNION ALL
                SELECT id AS ref_id, created_at, 'income' AS kind, amount FROM sales WHERE created_at >= :since
            ) u ORDER BY created_at DESC, kind ASC, ref_id DESC LIMIT 20 OFFSET 0
        """, {"since": DAY_30_AGO}),
        ("ledger_union_count_all", """
            SELECT count(*) FROM (
                SELECT id, created_at, 'expense' AS kind FROM settlements
                UNION ALL SELECT id, created_at, 'income' FROM sales
            ) u
        """, {}),
        ("ledger_union_page_all", """
            SELECT * FROM (
                SELECT id AS ref_id, created_at, 'expense' AS kind, amount FROM settlements
                UNION ALL SELECT id AS ref_id, created_at, 'income' AS kind, amount FROM sales
            ) u ORDER BY created_at DESC, kind ASC, ref_id DESC LIMIT 20 OFFSET 0
        """, {}),
        ("board_settled_today", """
            SELECT o.id, s.amount FROM settlements s JOIN orders o ON o.id = s.order_id
            WHERE s.created_at >= :today_start ORDER BY s.created_at DESC, s.id DESC
        """, {"today_start": TODAY_START}),
        ("latest_settlement_by_order", """
            SELECT id, amount FROM settlements WHERE order_id = :oid ORDER BY id DESC LIMIT 1
        """, {"oid": 900}),
        ("inventory_net_balance", """
            SELECT c.id,
                   coalesce(sum(CASE WHEN f.direction = 'in' THEN f.weight ELSE -f.weight END), 0),
                   coalesce(sum(CASE WHEN f.direction = 'in' THEN f.quantity ELSE -f.quantity END), 0),
                   max(CASE WHEN f.direction = 'in' THEN f.created_at END)
            FROM categories c JOIN categories p ON p.id = c.parent_id
            JOIN inventory_flows f ON f.category_id = c.id
            WHERE c.parent_id IS NOT NULL
            GROUP BY c.id, p.name
            HAVING max(CASE WHEN f.direction = 'in' THEN f.created_at END) IS NOT NULL
            ORDER BY p.name, c.name
        """, {}),
        ("inventory_flows_cat_dir_page", f"""
            SELECT id, weight FROM inventory_flows
            WHERE category_id = {BENCH_CATEGORY_ID} AND direction = 'out'
            ORDER BY created_at DESC, id DESC LIMIT 20 OFFSET 0
        """, {}),
        ("inventory_flows_cat_page", f"""
            SELECT id, weight FROM inventory_flows
            WHERE category_id = {BENCH_CATEGORY_ID}
            ORDER BY created_at DESC, id DESC LIMIT 20 OFFSET 0
        """, {}),
        ("inventory_flows_unfiltered_page", """
            SELECT id, weight FROM inventory_flows
            ORDER BY created_at DESC, id DESC LIMIT 20 OFFSET 0
        """, {}),
        ("sale_balance_check", f"""
            SELECT coalesce(sum(CASE WHEN direction = 'in' THEN weight ELSE -weight END), 0)
            FROM inventory_flows WHERE category_id = {BENCH_CATEGORY_ID}
        """, {}),
        ("category_flow_ref_counts", """
            SELECT category_id, count(*) FROM inventory_flows GROUP BY category_id
        """, {}),
        ("order_items_hydrate", f"""
            SELECT id, order_id, weight FROM order_items
            WHERE order_id IN ({', '.join(oids)}) ORDER BY id
        """, order_params),
        ("board_live_orders", """
            SELECT id, status FROM orders WHERE status IN ('pending', 'accepted')
            ORDER BY created_at DESC, id DESC
        """, {}),
        ("my_orders", """
            SELECT id, created_at FROM orders WHERE user_id = 1
            ORDER BY created_at DESC, id DESC LIMIT 20
        """, {}),
    ]


def collect_plans(engine, out_path: Path) -> list[dict]:
    rows = []
    raw_blocks = []
    with engine.connect() as conn:
        # 预热一轮（含分页非空断言），保证冷/热缓存口径一致
        for name, sql, params in build_queries():
            result_rows = conn.execute(text(sql), params).all()
            if name in ("inventory_flows_cat_dir_page", "inventory_flows_cat_page", "my_orders"):
                if len(result_rows) != 20:
                    raise RuntimeError(f"{name} 预期返回 20 行，实际 {len(result_rows)}")
            elif name == "order_items_hydrate" and len(result_rows) != 40:
                raise RuntimeError(f"{name} 预期返回 40 行，实际 {len(result_rows)}")
            elif name == "inventory_flows_unfiltered_page" and len(result_rows) != 20:
                raise RuntimeError(f"{name} 预期返回 20 行，实际 {len(result_rows)}")
            conn.rollback()
        for name, sql, params in build_queries():
            result = conn.execute(text("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql), params).scalar()
            if isinstance(result, str):
                result = json.loads(result)
            payload = result[0]
            plan = payload["Plan"]
            scans = []

            def walk(node):
                ntype = node.get("Node Type", "")
                if ntype in ("Seq Scan", "Index Scan", "Index Only Scan", "Bitmap Heap Scan"):
                    scans.append(ntype + (f"({node['Index Name']})" if "Index Name" in node else ""))
                for child in node.get("Plans", []):
                    walk(child)

            walk(plan)
            hit = plan.get("Shared Hit Blocks", 0)
            read = plan.get("Shared Read Blocks", 0)
            rows.append({
                "query": name,
                "ms": round(float(payload["Execution Time"]), 3),
                "hit": hit,
                "read": read,
                "root": plan.get("Node Type", ""),
                "scans": ", ".join(scans) or plan.get("Node Type", ""),
            })
            raw_blocks.append(f"=== {name} ===")
            raw_blocks.append(json.dumps(payload, ensure_ascii=False, indent=2))
            conn.rollback()
    out_path.write_text("\n\n".join(raw_blocks) + "\n", encoding="utf-8")
    return rows


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep-db", action="store_true", help="成功后保留临时基准库以便人工检查（失败仍强制清理）")
    args = parser.parse_args()

    base_url = make_url(get_settings().database_url).difference_update_query(["dbname"])
    bench_db = f"waste_recycling_bench_{os.getpid()}_{uuid.uuid4().hex[:6]}"
    if not re.fullmatch(r"[a-z0-9_]+", bench_db):
        raise SystemExit(f"非法临时库名: {bench_db}")
    bench_url = base_url.set(database=bench_db)
    admin_url = base_url.set(database="postgres")

    out_dir = REPO_ROOT / ".reviews" / "index-bench" / (
        datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{os.getpid()}"
    )
    out_dir.mkdir(parents=True, exist_ok=False)

    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    engine = None
    created = False
    succeeded = False
    try:
        with admin_engine.connect() as conn:
            conn.execute(text(f'CREATE DATABASE "{bench_db}"'))
            created = True
        print(f"[bench] created temp db {bench_db} -> {out_dir}")

        engine = create_engine(bench_url)
        with engine.connect() as conn:
            actual_db = conn.execute(text("SELECT current_database()")).scalar_one()
            if actual_db != bench_db:
                raise RuntimeError(f"拒绝在非临时库执行基准：current_database()={actual_db}")

        run_alembic(bench_url.render_as_string(hide_password=False), PRE_INDEX_REV)
        with engine.begin() as conn:
            seed_synthetic(conn)
            verify_workload(conn)
            cfg = {
                k: conn.execute(text(f"SHOW {k}")).scalar()
                for k in ("server_version", "shared_buffers", "random_page_cost", "effective_cache_size")
            }
        print(f"[bench] seeded 30k orders / 40k settlements / 40k sales / 120k flows; config={cfg}")

        before = collect_plans(engine, out_dir / "before.txt")
        run_alembic(bench_url.render_as_string(hide_password=False), POST_INDEX_REV)
        with engine.begin() as conn:
            for table in ("orders", "order_items", "settlements", "sales", "inventory_flows"):
                conn.execute(text(f"ANALYZE {table}"))
        after = collect_plans(engine, out_dir / "after.txt")

        lines = [
            f"# 0.20.0 索引性能基准（临时库 PostgreSQL {cfg['server_version']} EXPLAIN ANALYZE, BUFFERS）",
            "",
            f"- 迁移区间：`{PRE_INDEX_REV}` → `{POST_INDEX_REV}`（固定锚点，不含后续版本变更）",
            f"- 数据量：30,000 orders / 60,000 order_items / 40,000 settlements / 40,000 sales / 120,000 inventory_flows",
            f"- 实例参数：`shared_buffers={cfg['shared_buffers']}`, `random_page_cost={cfg['random_page_cost']}`, `effective_cache_size={cfg['effective_cache_size']}`",
            "",
            "| 查询 | Before (ms) | After (ms) | Before buffers (hit/read) | After buffers (hit/read) | Before 扫描 | After 扫描 |",
            "|---|---:|---:|---|---|---|---|",
        ]
        for b, a in zip(before, after):
            lines.append(
                f"| `{b['query']}` | {b['ms']:.2f} | {a['ms']:.2f} | {b['hit']}/{b['read']} | {a['hit']}/{a['read']} | {b['scans']} | {a['scans']} |"
            )
        lines += [
            "",
            "> 注：全表聚合（如 `inventory_net_balance`、`category_flow_ref_counts`）在 PG 下可能仍选 `Seq Scan + HashAggregate`（顺序读全表比随机回表更便宜），属正常优化器决策；收益重点看选择性查询、日期范围与 Top-N 排序分页。",
        ]
        report = "\n".join(lines) + "\n"
        (out_dir / "report.md").write_text(report, encoding="utf-8")
        print(report)
        print(f"[bench] report saved: {out_dir / 'report.md'}")
        succeeded = True
    finally:
        if engine is not None:
            engine.dispose()
        if created:
            if args.keep_db and succeeded:
                print(f"[bench] --keep-db: retained {bench_db}")
            else:
                with admin_engine.connect() as conn:
                    conn.execute(text(f'DROP DATABASE IF EXISTS "{bench_db}" WITH (FORCE)'))
                print(f"[bench] dropped temp db {bench_db}")
        admin_engine.dispose()


if __name__ == "__main__":
    main()
