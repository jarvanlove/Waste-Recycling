# -*- coding: utf-8 -*-
"""刀 4 管理端 QA 托架编排（venv Python 运行）：
1. 建临时隔离库（迁移+种子），起独立 uvicorn，全部走真实 HTTP API 播种订单与结算。
2. 起本地静态服务托管 admin/dist（SPA 回退 index.html，/api 反代到隔离后端并透传 X-Admin-Token）。
3. 调系统 Python Playwright 脚本实拍 1440×900 与 390×844 并采集交互/溢出/原生控件指标。
4. finally 只回收自己持有的子进程句柄并强删本轮临时库；校验开发库计数零变化、临时库零残留。
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from sqlalchemy import create_engine, text  # noqa: E402
from scripts.db.temp_db import create_temp_db, drop_temp_db  # noqa: E402

VENV_PY = REPO_ROOT / "server" / ".venv" / "Scripts" / "python.exe"
SYS_PY = Path(r"C:\Work\application\Python\python.exe")
DIST_DIR = REPO_ROOT / "admin" / "dist"
BUSINESS_TABLES = ("orders", "settlements", "sales", "inventory_flows")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def api(base: str, method: str, path: str, body=None, token: str | None = None, user_token: str | None = None):
    url = base + path
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("X-Admin-Token", token)
    if user_token:
        req.add_header("Authorization", f"Bearer {user_token}")
    try:
        resp_cm = urllib.request.urlopen(req, timeout=20)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"API {method} {path} -> {e.code}: {e.read().decode('utf-8', 'replace')}") from e
    with resp_cm as resp:
        raw = resp.read()
        return json.loads(raw.decode("utf-8")) if raw else {}


def business_counts(db_url: str) -> dict[str, int]:
    eng = create_engine(db_url)
    try:
        with eng.connect() as conn:
            return {t: int(conn.scalar(text(f"SELECT count(*) FROM {t}"))) for t in BUSINESS_TABLES}
    finally:
        eng.dispose()


def make_handler(api_port: int):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _proxy(self, body):
            target = f"http://127.0.0.1:{api_port}{self.path}"
            req = urllib.request.Request(target, data=body, method=self.command)
            for h in ("Content-Type", "X-Admin-Token", "Authorization"):
                v = self.headers.get(h)
                if v:
                    req.add_header(h, v)
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    self.send_response(r.status)
                    for h in ("Content-Type", "Content-Disposition"):
                        v = r.headers.get(h)
                        if v:
                            self.send_header(h, v)
                    payload = r.read()
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
            except urllib.error.HTTPError as e:
                payload = e.read()
                self.send_response(e.code)
                self.send_header("Content-Type", e.headers.get("Content-Type", "application/json"))
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        def _serve(self):
            parsed = urllib.parse.urlsplit(self.path)
            if parsed.path.startswith("/api/"):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else None
                self._proxy(body)
                return
            rel = parsed.path.lstrip("/") or "index.html"
            candidate = (DIST_DIR / rel).resolve()
            if not str(candidate).startswith(str(DIST_DIR.resolve())) or not candidate.is_file():
                candidate = DIST_DIR / "index.html"
            ctype = {
                ".html": "text/html; charset=utf-8",
                ".js": "application/javascript; charset=utf-8",
                ".css": "text/css; charset=utf-8",
                ".jpg": "image/jpeg",
                ".png": "image/png",
                ".svg": "image/svg+xml",
            }.get(candidate.suffix.lower(), "application/octet-stream")
            payload = candidate.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        do_GET = _serve
        do_POST = _serve
        do_PUT = _serve
        do_DELETE = _serve

    return Handler


def seed_scenario(base: str, token: str, password: str) -> dict:
    api(base, "PUT", "/api/site", {
        "name": "仓笑", "hours": "周一至周日 8:30–19:30",
        "addr": "青山区建设一路 128 号", "phone": "02786885678",
    }, token=token)
    # 把今日部分品类价格调一下，产生真实「今日价目」与调价记录
    cats = api(base, "GET", "/api/prices/categories", token=token)["items"]
    usable = [c for c in cats if c["name"] != "混装暂存" and c["pricing_type"] == "weight"]
    if usable:
        first = usable[0]
        new_p = round(float(first["unit_price"] or 1.0) + 0.1, 2)
        api(base, "PUT", "/api/prices/today", {"items": [{"category_id": first["category_id"], "unit_price": f"{new_p:.2f}"}]}, token=token)
        cats = api(base, "GET", "/api/prices/categories", token=token)["items"]

    def item(name_part: str, qty):
        for c in cats:
            if name_part in c["name"] and c["name"] != "混装暂存" and c.get("unit_price"):
                it = {"category_id": c["category_id"]}
                if c["pricing_type"] == "unit":
                    it["quantity"] = int(qty)
                else:
                    it["weight"] = str(qty)
                return it
        c = next(x for x in cats if x["name"] != "混装暂存" and x.get("unit_price"))
        return {"category_id": c["category_id"], "weight": "5"} if c["pricing_type"] != "unit" else {"category_id": c["category_id"], "quantity": 2}

    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    day_after = (date.today() + timedelta(days=2)).isoformat()

    def create_order(u, otype, items, sdate, slot, name, phone, addr, remark):
        body = {"type": otype, "slot_date": sdate, "time_slot": slot, "items": items, "remark": remark}
        if otype == "pickup":
            body["address"] = addr
        elif addr:
            body["address"] = addr
        if name:
            body["contact_name"] = name
        if phone:
            body["contact_phone"] = phone
        return api(base, "POST", "/api/orders", body, user_token=f"mock-qa-{u}")

    # 1 逾期上门单
    overdue = create_order("u1", "pickup", [item("纸板", "20"), item("空调", 1)], day_after, "09:00–12:00", "刘先生", "13857128890", "阳光花园 3栋 502室", "客户上午没空，需重新约时间")
    eng = create_engine(os.environ["QA_TEMP_DB_URL"])
    try:
        yday = (date.today() - timedelta(days=1)).isoformat()
        with eng.begin() as conn:
            conn.execute(text("UPDATE orders SET slot_date=:d, time_slot='09:00–12:00' WHERE id=:id"), {"d": yday, "id": overdue["id"]})
            # 昨日价目：基于今日价目微调几档，供「昨日价 / 涨跌对比」列展示真实差值（仅写临时库）
            today_iso = date.today().isoformat()
            conn.execute(text("INSERT INTO price_lists (effective_date) VALUES (:d) ON CONFLICT (effective_date) DO NOTHING"), {"d": yday})
            ylid = conn.execute(text("SELECT id FROM price_lists WHERE effective_date=:d"), {"d": yday}).scalar_one()
            rows = conn.execute(text(
                "SELECT pi.category_id, pi.unit_price, pi.unit FROM price_items pi "
                "JOIN price_lists pl ON pl.id=pi.price_list_id WHERE pl.effective_date=:td ORDER BY pi.category_id"
            ), {"td": today_iso}).fetchall()
            for idx, r in enumerate(rows):
                delta = 0.05 if idx % 3 == 0 else (0.10 if idx % 3 == 1 else 0.0)
                up = max(0.1, float(r.unit_price) - delta)
                conn.execute(text(
                    "INSERT INTO price_items (price_list_id, category_id, unit_price, unit) VALUES (:pl, :cid, :up, :u) "
                    "ON CONFLICT (price_list_id, category_id) DO NOTHING"
                ), {"pl": ylid, "cid": r.category_id, "up": f"{up:.2f}", "u": r.unit})
    finally:
        eng.dispose()

    # 2 普通待接单（上门收、备注与电话）
    create_order("u2", "pickup", [item("纸板", "15"), item("塑料", "6")], tomorrow, "14:00–17:00", "陈女士", "13966203312", "翠湖苑 7栋 102室", "纸箱已捆好放一楼门口，到了打电话")
    # 3 送到站待接单
    create_order("u3", "dropoff", [item("铜", "2")], tomorrow, "09:00–12:00", "", "13788901145", "", "")
    # 4 已接单待上门（称重台关联用，含手机尾号备注）
    o4 = create_order("u4", "pickup", [item("纸板", "12.4"), item("塑料", "3.2")], tomorrow, "14:00–17:00", "王女士", "13857128890", "阳光花园 3栋 502室", "纸箱淋湿了一点，到了请电话联系")
    api(base, "POST", f"/api/admin/orders/{o4['id']}/accept", {}, token=token)
    # 5 送到站已接单
    o5 = create_order("u5", "dropoff", [item("铁", "18")], day_after, "18:00–20:00", "周先生", "15971206633", "站柜台 2 号窗口", "")
    api(base, "POST", f"/api/admin/orders/{o5['id']}/accept", {}, token=token)
    # 6 另一张已接预约单（手机称重台预载用）
    o6 = create_order("u6", "pickup", [item("纸板", "8"), item("报纸", "6")], tomorrow, "09:00–12:00", "郑阿姨", "13697201188", "建设一路 55 号 1 楼", "楼梯房三楼，麻烦带编织袋")
    api(base, "POST", f"/api/admin/orders/{o6['id']}/accept", {}, token=token)

    # 7 已完成结算两笔（一笔微信抹零、一笔现金）
    for idx, (u, method, disc, qtyw) in enumerate((("u7", "wechat_transfer", "0.32", "5.5"), ("u8", "cash", "0.40", "16"))):
        o = create_order(u, "dropoff", [item("纸", qtyw)], tomorrow, "14:00–17:00", "孙师傅" if idx == 0 else "", "13800138890", "和平大道 12 号", "")
        api(base, "POST", f"/api/admin/orders/{o['id']}/accept", {}, token=token)
        api(base, "POST", "/api/settlements", {
            "order_id": o["id"],
            "items": [{"category_id": it["category_id"], **({"weight": it["weight"]} if "weight" in it else {"quantity": it["quantity"]})} for it in o["items"]],
            "method": method,
            "discount_amount": disc,
        }, token=token)

    # 8 已取消订单 1 笔（历史 tab 可见）
    oc = create_order("u9", "pickup", [item("纸", "10")], tomorrow, "14:00–17:00", "吴先生", "13511112222", "临江大道 9 号", "临时有事取消")
    api(base, "POST", f"/api/admin/orders/{oc['id']}/cancel", {}, token=token)

    return {"deskMobileOrderId": o6["id"], "deskSampleOrderId": o4["id"]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--admin-password", default="QaAdmin-Only-2026x")
    args = ap.parse_args()

    # 用应用自身配置的库地址作为基地址（与临时库同一实例）
    sys.path.insert(0, str(REPO_ROOT / "server"))
    from app.config import get_settings  # noqa: E402
    base_db_url = get_settings().database_url
    before_counts = business_counts(base_db_url)

    temp_url = create_temp_db("verify", seed=True)
    os.environ["QA_TEMP_DB_URL"] = temp_url
    token_env = os.environ["TEMP_DB_OWNER_TOKEN"]
    oid_env = os.environ["TEMP_DB_OWNER_OID"]

    api_port = free_port()
    web_port = free_port()
    admin_token_static = "qa-static-admin-token"
    uv_proc = None
    httpd = None
    temp_leftover_check = None
    try:
        env = os.environ.copy()
        env.update({
            "DATABASE_URL": temp_url,
            "MOCK_LOGIN_ENABLED": "true",
            "ADMIN_TOKEN": admin_token_static,
            "ADMIN_PASSWORD": args.admin_password,
            "SESSION_SECRET": "qa-session-secret-9f8e7d6c5b4a3210" * 2,
            "WECHAT_APPID": "",
            "WECHAT_SECRET": "",
            "MINIMAX_API_KEY": "",
            "DEEPSEEK_API_KEY": "",
            "UVICORN_RELOAD": "0",
        })
        log_path = REPO_ROOT / ".reviews" / "qa-admin-uvicorn.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        logf = open(log_path, "wb")
        uv_proc = subprocess.Popen(
            [str(VENV_PY), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(api_port), "--workers", "1"],
            cwd=str(REPO_ROOT / "server"), env=env, stdout=logf, stderr=subprocess.STDOUT,
        )
        api_base = f"http://127.0.0.1:{api_port}"
        ready = False
        for _ in range(60):
            if uv_proc.poll() is not None:
                raise RuntimeError(f"uvicorn 提前退出，见 {log_path}")
            try:
                urllib.request.urlopen(f"{api_base}/health", timeout=2)
                ready = True
                break
            except Exception:
                time.sleep(0.5)
        if not ready:
            raise RuntimeError("uvicorn 就绪超时")

        login_resp = api(api_base, "POST", "/api/admin/auth/login", {"password": args.admin_password})
        session_token = login_resp["token"]
        info = seed_scenario(api_base, session_token, args.admin_password)
        info["adminTokenStatic"] = admin_token_static  # 仅托架内部 API 核对使用，不进提交物

        httpd = ThreadingHTTPServer(("127.0.0.1", web_port), make_handler(api_port))
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()

        out_json = REPO_ROOT / "docs" / "design" / "qa" / "admin-harness-result.json"
        cap_cmd = [
            str(SYS_PY), str(REPO_ROOT / "qa" / "admin-harness" / "capture.py"),
            "--base-url", f"http://127.0.0.1:{web_port}",
            "--password", args.admin_password,
            "--session-token", session_token,
            "--seed-info", json.dumps({"deskMobileOrderId": info["deskMobileOrderId"]}),
            "--repo", str(REPO_ROOT),
            "--result-json", str(out_json),
        ]
        r = subprocess.run(cap_cmd, cwd=str(REPO_ROOT), env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=600)
        if r.returncode != 0:
            raise RuntimeError(f"Playwright 实拍脚本失败 exit={r.returncode}")
        result = json.loads(out_json.read_text(encoding="utf-8"))
        out_json.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
        print("CAPTURE OK ->", out_json)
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
        dropped = drop_temp_db(temp_url, token_env, oid_env)
        print("Dropped temp db:", dropped)
        after_counts = business_counts(base_db_url)
        print("Dev DB counts before/after:", before_counts, after_counts)
        assert before_counts == after_counts, f"开发库业务表计数变化：{before_counts} -> {after_counts}"

        admin_db = base_db_url.rsplit("/", 1)[0] + "/postgres"
        eng_admin = create_engine(admin_db, isolation_level="AUTOCOMMIT")
        with eng_admin.connect() as conn:
            leftover = [r[0] for r in conn.execute(text("SELECT datname FROM pg_database WHERE datname LIKE 'waste_recycling_verify_%'"))]
        eng_admin.dispose()
        # 只检查本轮库名已消失（不碰并发运行的其他 verify 任务）
        temp_name = temp_url.rsplit("/", 1)[1].split("?")[0]
        print("Temp db name removed confirmed:", temp_name not in leftover)
        assert temp_name not in leftover
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
