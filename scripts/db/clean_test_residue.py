"""Apply the user-reviewed 2026-12-21 development-data cleanup exactly once.

The adjacent JSON manifest freezes row IDs, full table content digests, the
PostgreSQL instance identity and the independent backup digest. --apply refuses
any changed/new data instead of rediscovering targets. Default is read-only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVER_ROOT = REPO_ROOT / "server"
sys.path.insert(0, str(SERVER_ROOT))

from app.config import get_settings  # noqa: E402

PLAN_PATH = Path(__file__).with_name("clean_test_residue_20261221.json")
DELETE_ORDER = (
    "agent_messages", "inventory_flows", "order_items", "settlements", "sales",
    "orders", "agent_sessions", "addresses", "users",
)
SITE_FIELDS = (
    "name", "hours", "addr", "phone", "llm_provider",
    "llm_primary_model", "llm_backup_model", "llm_auto_refresh",
)
DB_OPTIONS = "-c statement_timeout=30000 -c lock_timeout=10000"


def _in_sql(column: str, values: list[int]) -> tuple[str, dict]:
    if not values:
        return "FALSE", {}
    params = {f"v{i}": value for i, value in enumerate(values)}
    return f"{column} IN ({','.join(f':v{i}' for i in range(len(values)))})", params


def _table_digest(conn, table: str) -> str:
    """Hash every business field, not just IDs/counts; ::text keeps PG normalization stable."""
    digest = hashlib.sha256()
    rows = conn.execute(text(f"SELECT id,row_to_json(t)::text FROM {table} t ORDER BY id"))
    for row_id, payload in rows:
        digest.update(f"{row_id}:".encode("utf-8"))
        digest.update(payload.encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def _verify_backup(plan: dict) -> None:
    path = Path(plan["source_backup"])
    if path.parent.name != "manual-pre-clean-20261221" or not path.is_file():
        raise RuntimeError("独立清洗前恢复点不存在或目录不符，拒绝 apply")
    if path.stat().st_size != plan["source_backup_size"]:
        raise RuntimeError("独立恢复点大小与清单不符，拒绝 apply")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != plan["source_backup_sha256"]:
        raise RuntimeError("独立恢复点 SHA-256 与清单不符，拒绝 apply")
    with path.open("rb") as handle:
        if handle.read(5) != b"PGDMP":
            raise RuntimeError("独立恢复点不是 PostgreSQL custom dump，拒绝 apply")


def _instance_errors(conn, plan: dict) -> list[str]:
    row = conn.execute(
        text(
            "SELECT (SELECT system_identifier FROM pg_control_system()),"
            "inet_server_addr(),inet_server_port(),current_user,current_database()"
        )
    ).one()
    actual = {
        "system_identifier": str(row[0]),
        "host": str(row[1]),
        "port": row[2],
        "username": row[3],
        "database": row[4],
    }
    expected = {key: plan[key] for key in actual}
    if actual["host"] == "::1":
        actual["host"] = "127.0.0.1"
    return [] if actual == expected else [f"实际 PostgreSQL 实例身份不符：{actual}"]


def _snapshot_errors(conn, plan: dict, *, lock: bool) -> list[str]:
    errors = []
    for table, expected in plan["expected_totals"].items():
        actual = conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()
        if actual != expected:
            errors.append(f"{table}: 当前 {actual}，已确认快照 {expected}")
        actual_digest = _table_digest(conn, table)
        if actual_digest != plan["table_digests"][table]:
            errors.append(f"{table}: 行内容摘要与已确认快照不同（含原地修改）")
    suffix = " FOR UPDATE" if lock else ""
    site = dict(conn.execute(
        text(f"SELECT {','.join(SITE_FIELDS)} FROM site_settings WHERE id=1{suffix}")
    ).mappings().one())
    if site != plan["expected_site"]:
        errors.append("site_settings: 当前配置与清洗前快照不同")
    return errors


def _manifest_errors(plan: dict) -> list[str]:
    """The approved delete set must be unique and disjoint from every preserved object."""
    errors = []
    targets = plan["target_ids"]
    for table, ids in targets.items():
        if len(ids) != len(set(ids)):
            errors.append(f"{table}: 删除 ID 存在重复")
    for table, preserved_rows in plan["preserved_row_sha256"].items():
        preserved_ids = {int(row_id) for row_id in preserved_rows}
        conflicts = sorted(preserved_ids & set(targets[table]))
        if conflicts:
            errors.append(f"{table}: 保留 ID 与删除清单冲突 {conflicts}")
        for row_id, digest in preserved_rows.items():
            if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
                errors.append(f"{table}:{row_id}: 保留行 SHA-256 格式无效")
    return errors


def _verify_preserved(conn, plan: dict) -> None:
    """Compare every business field without committing raw user/order identifiers to git."""
    for table, preserved_rows in plan["preserved_row_sha256"].items():
        for raw_id, expected_digest in preserved_rows.items():
            row_id = int(raw_id)
            payload = conn.execute(
                text(f"SELECT row_to_json(t)::text FROM {table} t WHERE id=:id"), {"id": row_id}
            ).scalar_one_or_none()
            actual_digest = hashlib.sha256(payload.encode("utf-8")).hexdigest() if payload is not None else None
            if actual_digest != expected_digest:
                raise RuntimeError(f"{table}:{row_id} 保留行完整摘要核验失败，事务回滚")


def _report(conn, plan: dict, errors: list[str]) -> None:
    print("=== 2026-12-21 已确认清洗清单（固定 ID + 全行摘要） ===")
    for table in ("orders", "settlements", "sales", "inventory_flows", "users", "addresses"):
        total = conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()
        print(f"{table:<18} 当前 {total:>4}；计划删除 {len(plan['target_ids'][table]):>4}")
    print("保留：审批清单中的真实用户、订单、明细和 4 条卖货；仅记录 ID 与全行 SHA-256。")
    print(f"独立恢复点：{plan['source_backup']}")
    if errors:
        print("\n实例内容已变化（可能已清洗、已有新经营数据或行被原地修改），禁止 apply：")
        for error in errors:
            print(" -", error)
    else:
        print("\n当前数据库与已确认清洗前快照逐行一致。")


def _apply(conn, plan: dict) -> None:
    for table in DELETE_ORDER:
        ids = plan["target_ids"][table]
        clause, params = _in_sql("id", ids)
        result = conn.execute(text(f"DELETE FROM {table} WHERE {clause}"), params)
        if result.rowcount != len(ids):
            raise RuntimeError(f"{table} 删除数 {result.rowcount} != 已确认 {len(ids)}，事务回滚")
        print(f"deleted {table}: {result.rowcount}")

    # 仅改品牌；其他站点/LLM 配置已在快照中逐项核验，绝不被重置。
    result = conn.execute(text("UPDATE site_settings SET name=:name WHERE id=1"), {"name": "仓笑"})
    if result.rowcount != 1:
        raise RuntimeError("站点品牌更新失败，事务回滚")
    _verify_preserved(conn, plan)
    print("真实微信用户、订单、明细及 4 条卖货逐项保留核验通过。")
    for table, expected_before in plan["expected_totals"].items():
        expected_after = expected_before - len(plan["target_ids"][table])
        actual = conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()
        if actual != expected_after:
            raise RuntimeError(f"{table} 清洗后 {actual} != {expected_after}，事务回滚")
    print("删除数与保留计数核对通过；等待事务提交。")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Apply the frozen manifest after all identity checks")
    args = parser.parse_args()
    plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    manifest_errors = _manifest_errors(plan)
    if manifest_errors:
        raise SystemExit("清洗清单无效，拒绝执行：" + "；".join(manifest_errors))
    url = make_url(get_settings().database_url)
    if url.query:
        raise SystemExit("拒绝执行：一次性清洗不接受任何 URL 查询参数，防止连接目标被覆盖")
    if (
        url.database != plan["database"]
        or url.host not in {"127.0.0.1", "localhost", "::1"}
        or (url.port or 5432) != plan["port"]
        or url.username != plan["username"]
    ):
        raise SystemExit("拒绝执行：目标必须是本机 5432 的 waste/waste_recycling 开发实例")
    if args.apply:
        _verify_backup(plan)

    engine = create_engine(url, connect_args={"connect_timeout": 10, "options": DB_OPTIONS})
    applied = False
    try:
        with engine.begin() as conn:
            instance_errors = _instance_errors(conn, plan)
            if instance_errors:
                raise SystemExit("；".join(instance_errors))
            if args.apply:
                tables = ", ".join([*plan["expected_totals"], "site_settings"])
                conn.execute(text(f"LOCK TABLE {tables} IN SHARE ROW EXCLUSIVE MODE"))
            errors = _snapshot_errors(conn, plan, lock=args.apply)
            _report(conn, plan, errors)
            if errors:
                if args.apply:
                    raise SystemExit("快照不匹配，未删除或修改任何数据")
                conn.rollback()
            elif args.apply:
                _apply(conn, plan)
                applied = True
            else:
                print("当前仅 dry-run，未删除或修改任何数据。")
                conn.rollback()
    finally:
        engine.dispose()
    if applied:
        print("清洗事务已提交；真实用户、订单、明细和 4 条卖货记录均已逐项核对。")


if __name__ == "__main__":
    main()
