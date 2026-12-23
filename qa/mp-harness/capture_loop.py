# -*- coding: utf-8 -*-
"""0.25.0 刀 5 小程序「我的欠款 + 开启微信提醒」实拍采集（用系统 Python 运行）。

隔离临时库 + 独立 uvicorn（下发非空 WECHAT_TPL_* 模板 ID）→ 真实 API 造两笔赊账 + 一笔部分还款 →
375×812 托架实拍 mine / order-detail 并验证订阅授权桩与 /api/notify/subscribe 上报。
"""
import json
import os
import pathlib
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from capture import (  # noqa: E402
    ADMIN_TOKEN, HARNESS, METRICS_JS, QA_DIR, ROOT, STATE_FILE, USER_TOKEN, VENV_PY,
    free_port, http,
)


def seed_credit(api_base: str) -> dict:
    http("PUT", f"{api_base}/api/site", {"name": "仓笑", "hours": "8:30–19:30", "addr": "青山区建设一路128号", "phone": "13812345678"}, admin=True)
    http("PUT", f"{api_base}/api/user/profile", {"nickname": "王女士", "phone": "13857128890"}, token=USER_TOKEN)
    by_name = {it["category_name"]: it for it in http("GET", f"{api_base}/api/prices/today")["items"]}
    paper = by_name["纸板"]["category_id"]

    credit_orders = []
    for idx, w in enumerate(("12", "8"), start=1):
        order = http("POST", f"{api_base}/api/orders", {
            "type": "dropoff", "contact_name": "王女士", "contact_phone": "13857128890",
            "items": [{"category_id": paper, "weight": w}],
        }, token=USER_TOKEN)
        http("POST", f"{api_base}/api/admin/orders/{order['id']}/accept", admin=True)
        http("POST", f"{api_base}/api/settlements", {
            "order_id": order["id"], "items": [{"category_id": paper, "weight": w}],
            "method": "credit", "idempotency_key": f"mp-credit-seed-{idx}",
        }, admin=True)
        credit_orders.append(order["id"])

    credits = http("GET", f"{api_base}/api/admin/credits", admin=True)
    mine_before = http("GET", f"{api_base}/api/credits/mine", token=USER_TOKEN)
    cust = next(c for c in credits["items"] if c["phone"] == "13857128890")
    http("POST", f"{api_base}/api/admin/credits/repay", {
        "customer_key": cust["customer_key"], "amount": "10.00", "method": "wechat_transfer",
        "idempotency_key": "mp-repay-seed-1",
    }, admin=True)
    mine_after = http("GET", f"{api_base}/api/credits/mine", token=USER_TOKEN)
    assert float(mine_after["balance"]) < float(mine_before["balance"]), (mine_before, mine_after)
    print(f"Seeded credit: before={mine_before['balance']} after={mine_after['balance']} order0={credit_orders[0]}")
    return {"order_id": credit_orders[0], "balance": mine_after["balance"]}


def main() -> int:
    HARNESS.joinpath("dist").mkdir(parents=True, exist_ok=True)
    api_port = free_port()
    web_port = free_port()
    api_base = f"http://127.0.0.1:{api_port}"
    web_base = f"http://127.0.0.1:{web_port}"

    subprocess.run([str(VENV_PY), str(HARNESS / "seed_demo.py"), "create", str(STATE_FILE)], cwd=ROOT, check=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    subprocess.run([str(VENV_PY), str(HARNESS / "seed_demo.py"), "prepare", state["url"]], cwd=ROOT, check=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})

    env = {
        **os.environ,
        "DATABASE_URL": state["url"],
        "MOCK_LOGIN_ENABLED": "true",
        "ADMIN_TOKEN": ADMIN_TOKEN,
        "WECHAT_APPID": "",
        "WECHAT_SECRET": "",
        "WECHAT_TPL_ACCEPT": "QA_TPL_ACCEPT",
        "WECHAT_TPL_RESLOT": "QA_TPL_RESLOT",
        "WECHAT_TPL_DONE": "QA_TPL_DONE",
        "PYTHONIOENCODING": "utf-8",
    }
    uv_log = open(HARNESS / "dist" / "uvicorn-loop.log", "wb")
    uvicorn = subprocess.Popen(
        [str(VENV_PY), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(api_port)],
        cwd=ROOT / "server", env=env, stdout=uv_log, stderr=subprocess.STDOUT,
    )
    srv_log = open(HARNESS / "dist" / "serve-loop.log", "wb")
    server_proc = None
    result = {"metrics": {}, "checks": {}}
    try:
        for _ in range(120):
            try:
                http("GET", f"{api_base}/api/site", timeout=2)
                break
            except Exception:
                time.sleep(0.5)
        else:
            raise RuntimeError("临时后端未就绪")

        seeded = seed_credit(api_base)
        site_pub = http("GET", f"{api_base}/api/site")
        result["checks"]["siteTplPublished"] = [site_pub.get("wechat_tpl_accept"), site_pub.get("wechat_tpl_reslot"), site_pub.get("wechat_tpl_done")]
        subprocess.run([str(VENV_PY), str(HARNESS / "build_runtime.py")], cwd=ROOT, check=True)

        server_proc = subprocess.Popen(
            [sys.executable, str(HARNESS / "serve.py"), "--port", str(web_port), "--api-port", str(api_port)],
            cwd=ROOT, stdout=srv_log, stderr=subprocess.STDOUT,
        )
        time.sleep(0.8)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            ctx = browser.new_context(viewport={"width": 375, "height": 812}, device_scale_factor=1, locale="zh-CN")

            def open_page(short: str, query: str = ""):
                pg = ctx.new_page()
                pg.goto(f"{web_base}/{short}.html" + (f"?{query}" if query else ""), wait_until="networkidle")
                pg.evaluate("() => window.__idle(8000)")
                pg.wait_for_timeout(200)
                return pg

            def shot(pg, rel: str):
                out = QA_DIR / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(out))
                m = pg.evaluate(METRICS_JS)
                m["winInnerWidth"] = pg.evaluate("() => window.innerWidth")
                m["docScrollWidth"] = pg.evaluate("() => document.documentElement.scrollWidth")
                m["pageErrors"] = getattr(pg, "_loop_errors", [])
                result["metrics"][rel] = m
                print(f"SHOT {rel} bodySW={m['scrollWidth']} docSW={m['docScrollWidth']} minFont={m['minFontPx']} below12={m['below12PxCount']} minTouchH={m['minTouchH']}")

            # 1. 我的 → 我的欠款
            pg = open_page("mine")
            pg._loop_errors = []
            pg.on("pageerror", lambda e: pg._loop_errors.append(str(e)))
            pg.wait_for_selector(".credit-card")
            result["checks"]["mineCreditBalance"] = pg.locator(".credit-amt").inner_text()
            shot(pg, "mine-u1/m9b-mine-credit-collapsed.png")
            pg.locator(".credit-main").click()
            pg.wait_for_selector(".credit-detail")
            pg.evaluate("() => document.querySelector('.credit-card').scrollIntoView({ block: 'center' })")
            pg.wait_for_timeout(200)
            shot(pg, "mine-u1/m9c-mine-credit-expanded.png")
            result["checks"]["creditRecordRows"] = pg.locator(".credit-rec").count()
            result["checks"]["mineDocNoOverflow"] = result["metrics"]["mine-u1/m9c-mine-credit-expanded.png"]["docScrollWidth"] == 375
            pg.close()

            # 2. 订单详情：已完成赊账单 + 开启微信提醒
            sub_requests = []
            pg = open_page("order-detail", f"id={seeded['order_id']}")
            pg._loop_errors = []
            pg.on("pageerror", lambda e: pg._loop_errors.append(str(e)))
            pg.on("request", lambda req: sub_requests.append(req.post_data) if "/api/notify/subscribe" in req.url and req.method == "POST" else None)
            pg.wait_for_selector(".notify-card", timeout=8000)
            result["checks"]["creditHeroTitle"] = pg.evaluate("() => window.__page.data.view.heroTitle")
            result["checks"]["creditTotalLabel"] = pg.evaluate("() => window.__page.data.view.totalLabel")
            pg.evaluate("() => document.querySelector('.settle-way, .notify-card').scrollIntoView({ block: 'center' })")
            pg.wait_for_timeout(150)
            shot(pg, "mp-order-flow-u1/m7b-credit-detail-notify-375.png")

            pg.locator(".notify-btn").click()
            pg.evaluate("() => window.__idle(8000)")
            pg.wait_for_timeout(400)
            calls = pg.evaluate("() => window.__wxCalls.filter(c => c.api === 'requestSubscribeMessage')")
            result["checks"]["wxRequestSubscribeCalls"] = calls
            result["checks"]["notifySubscribePosts"] = [json.loads(b) for b in sub_requests if b]
            result["checks"]["notifyToasts"] = pg.evaluate("() => window.__toasts")
            pg.evaluate("() => document.querySelector('.notify-card').scrollIntoView({ block: 'center' })")
            pg.wait_for_timeout(150)
            shot(pg, "mp-order-flow-u1/m7c-credit-detail-notify-on-375.png")
            result["checks"]["orderDetailDocNoOverflow"] = result["metrics"]["mp-order-flow-u1/m7c-credit-detail-notify-on-375.png"]["docScrollWidth"] == 375
            pg.close()

            # 3. 未配置模板时不渲染开启提醒卡片（路由拦截 /api/site 返回空模板 ID）
            pg3 = ctx.new_page()
            def strip_tpl(route):
                resp = route.fetch()
                data = resp.json()
                for k in ("wechat_tpl_accept", "wechat_tpl_reslot", "wechat_tpl_done"):
                    data[k] = ""
                route.fulfill(response=resp, json=data)
            pg3.route("**/api/site**", strip_tpl)
            pg3.goto(f"{web_base}/order-detail.html?id={seeded['order_id']}", wait_until="networkidle")
            pg3.evaluate("() => window.__idle(8000)")
            pg3.wait_for_timeout(200)
            result["checks"]["canNotifyWhenTemplatesEmpty"] = pg3.evaluate("() => window.__page.data.canNotify")
            result["checks"]["notifyCardCountWhenTemplatesEmpty"] = pg3.locator(".notify-card").count()
            pg3.close()

            ctx.close()
            browser.close()

        out_json = QA_DIR / "mp-loop-harness-result.json"
        out_json.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
        print("MP_LOOP_CAPTURE_DONE")
        return 0
    finally:
        if server_proc is not None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server_proc.kill()
                server_proc.wait(timeout=10)
        uvicorn.terminate()
        try:
            uvicorn.wait(timeout=15)
        except subprocess.TimeoutExpired:
            uvicorn.kill()
            uvicorn.wait(timeout=10)
        uv_log.close()
        srv_log.close()
        subprocess.run(
            [str(VENV_PY), str(HARNESS / "seed_demo.py"), "drop", state["url"], state["owner_token"], str(state["owner_oid"])],
            cwd=ROOT, check=False, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        if STATE_FILE.exists():
            STATE_FILE.unlink()


if __name__ == "__main__":
    raise SystemExit(main())
