# -*- coding: utf-8 -*-
"""0.25.0 刀 5 管理端截图托架编排（server/.venv Python 运行）：
隔离临时库 + 真实密码登录 + 真实 API 播种赊账/还款/混装批次 → 静态 dist + API 反代 → 系统 Python Playwright 实拍。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import date, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_admin_qa as qa  # noqa: E402

REPO_ROOT = qa.REPO_ROOT
EXTRA_TABLES = ("credit_records", "mixed_batches", "notification_logs")


def seed_loop_scenario(base: str, token: str) -> None:
    cats = qa.api(base, "GET", "/api/categories", token=token)["items"]
    w_cats = [c for c in cats if c["parent_id"] is not None and c["pricing_type"] == "weight" and c["name"] != "混装暂存"]
    cat_a = w_cats[0]
    cat_b = w_cats[1] if len(w_cats) > 1 else w_cats[0]

    def credit_settle(name: str, phone: str, weight: str, price: str, disc: str = "0") -> None:
        body = {
            "items": [{"category_id": cat_a["id"], "weight": weight, "unit_price": price}],
            "method": "credit", "contact_name": name, "contact_phone": phone,
        }
        if float(disc) > 0:
            body["discount_amount"] = disc
        qa.api(base, "POST", "/api/settlements", body, token=token)

    # 张大姐：两笔挂账（含抹零）+ 一笔现金还款 → 余额 28.50，流水三类俱全
    credit_settle("张大姐", "13800001111", "12", "2.50", "0.50")   # 29.50
    credit_settle("张大姐", "13800001111", "10", "1.50")           # +15.00 = 44.50
    qa.api(base, "POST", "/api/admin/credits/repay", {
        "customer_key": "p:13800001111", "amount": "16.00", "method": "cash", "idempotency_key": "seed-repay-zdj",
    }, token=token)
    credit_settle("陈阿姨", "13766668888", "8", "5.65")             # 45.20
    credit_settle("李师傅", "13911112222", "5", "3.70")             # 18.50

    # 混装批次 3 批：A 已部分拆剩 8kg、B 未拆 10kg、C 已拆完结
    b1 = qa.api(base, "POST", "/api/admin/mixed-batches", {
        "total_weight": "20", "gross_amount": "66.66", "discount_amount": "0.66",
        "method": "cash", "contact_name": "批发老赵", "idempotency_key": "seed-mb-1",
    }, token=token)
    qa.api(base, "POST", f"/api/admin/mixed-batches/{b1['id']}/sort", {
        "items": [{"category_id": cat_a["id"], "weight": "12"}], "idempotency_key": "seed-mb-1-sort",
    }, token=token)

    qa.api(base, "POST", "/api/admin/mixed-batches", {
        "total_weight": "10", "gross_amount": "35", "method": "wechat_transfer",
        "contact_name": "刘师傅", "idempotency_key": "seed-mb-2",
    }, token=token)

    b3 = qa.api(base, "POST", "/api/admin/mixed-batches", {
        "total_weight": "15", "gross_amount": "50", "method": "cash",
        "contact_name": "何老板", "idempotency_key": "seed-mb-3",
    }, token=token)
    qa.api(base, "POST", f"/api/admin/mixed-batches/{b3['id']}/sort", {
        "items": [{"category_id": cat_a["id"], "weight": "9"}, {"category_id": cat_b["id"], "weight": "6"}],
        "idempotency_key": "seed-mb-3-sort",
    }, token=token)

    qa.api(base, "POST", "/api/sales", {
        "amount": "1280.00", "memo": "卖给下游打包站（纸板 1.2 吨）", "method": "wechat_transfer",
        "idempotency_key": "seed-sale-1",
    }, token=token)


def main() -> int:
    password = "QaAdmin-Only-2026x"
    sys.path.insert(0, str(REPO_ROOT / "server"))
    from app.config import get_settings
    base_db_url = get_settings().database_url
    from sqlalchemy import create_engine, text

    def all_counts() -> dict[str, int]:
        eng = create_engine(base_db_url)
        try:
            with eng.connect() as conn:
                return {t: int(conn.scalar(text(f"SELECT count(*) FROM {t}"))) for t in (*("orders", "settlements", "sales", "inventory_flows"), *EXTRA_TABLES)}
        finally:
            eng.dispose()

    before_counts = all_counts()

    temp_url = qa.create_temp_db("verify", seed=True)
    os.environ["QA_TEMP_DB_URL"] = temp_url
    token_env = os.environ["TEMP_DB_OWNER_TOKEN"]
    oid_env = os.environ["TEMP_DB_OWNER_OID"]

    api_port = qa.free_port()
    web_port = qa.free_port()
    uv_proc = None
    httpd = None
    try:
        env = os.environ.copy()
        env.update({
            "DATABASE_URL": temp_url,
            "MOCK_LOGIN_ENABLED": "true",
            "ADMIN_TOKEN": "qa-static-admin-token",
            "ADMIN_PASSWORD": password,
            "SESSION_SECRET": "qa-session-secret-9f8e7d6c5b4a3210" * 2,
            "WECHAT_APPID": "",
            "WECHAT_SECRET": "",
            "WECHAT_TPL_ACCEPT": "",
            "WECHAT_TPL_RESLOT": "",
            "WECHAT_TPL_DONE": "",
            "MINIMAX_API_KEY": "",
            "DEEPSEEK_API_KEY": "",
            "UVICORN_RELOAD": "0",
        })
        log_path = REPO_ROOT / ".reviews" / "qa-loop-uvicorn.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        logf = open(log_path, "wb")
        uv_proc = subprocess.Popen(
            [str(qa.VENV_PY), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(api_port), "--workers", "1"],
            cwd=str(REPO_ROOT / "server"), env=env, stdout=logf, stderr=subprocess.STDOUT,
        )
        api_base = f"http://127.0.0.1:{api_port}"
        for _ in range(60):
            if uv_proc.poll() is not None:
                raise RuntimeError(f"uvicorn 提前退出，见 {log_path}")
            try:
                urllib.request.urlopen(f"{api_base}/health", timeout=2)
                break
            except Exception:
                time.sleep(0.5)

        token = qa.api(api_base, "POST", "/api/admin/auth/login", {"password": password})["token"]
        qa.seed_scenario(api_base, token, password)
        seed_loop_scenario(api_base, token)

        httpd = ThreadingHTTPServer(("127.0.0.1", web_port), qa.make_handler(api_port))
        import threading
        threading.Thread(target=httpd.serve_forever, daemon=True).start()

        out_json = REPO_ROOT / "docs" / "design" / "qa" / "admin-loop-harness-result.json"
        cmd = [
            str(qa.SYS_PY), str(REPO_ROOT / "qa" / "admin-harness" / "capture_loop.py"),
            "--base-url", f"http://127.0.0.1:{web_port}",
            "--password", password,
            "--session-token", token,
            "--result-json", str(out_json),
        ]
        r = subprocess.run(cmd, cwd=str(REPO_ROOT), env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=600)
        if r.returncode != 0:
            raise RuntimeError(f"capture_loop 失败 exit={r.returncode}")
    finally:
        if httpd is not None:
            httpd.shutdown()
            httpd.server_close()
        if uv_proc is not None:
            uv_proc.terminate()
            try:
                uv_proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                uv_proc.kill()
                uv_proc.wait(timeout=10)
        qa.drop_temp_db(temp_url, token_env, oid_env)
        after_counts = all_counts()
        print("Dev DB counts before/after:", before_counts, after_counts)
        assert before_counts == after_counts, f"开发库业务表计数变化：{before_counts} -> {after_counts}"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
