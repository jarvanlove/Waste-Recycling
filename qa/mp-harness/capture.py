# -*- coding: utf-8 -*-
"""刀 3 小程序真实页面截图采集脚本（用系统 Python 运行，需已装 playwright）。

流程：建隔离临时库 → 起隔离 uvicorn（独立端口，绝不碰开发库 8000）→ 经真实 HTTP API 造演示数据 →
构建托架并在 375×812 视口用真实 WXML/WXSS/JS 跑各页面状态截图 → 保存截图与实测指标 → 停服务并销毁临时库。

用法：python qa/mp-harness/capture.py
"""
import base64
import datetime as dt
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[2]
VENV_PY = ROOT / "server" / ".venv" / "Scripts" / "python.exe"
HARNESS = ROOT / "qa" / "mp-harness"
QA_DIR = ROOT / "docs" / "design" / "qa"
STATE_FILE = HARNESS / "dist" / "temp_db_state.json"

ADMIN_TOKEN = "qa-admin-token"
USER_TOKEN = "mock-qa-demo"

METRICS_JS = r"""
() => {
  const body = document.getElementById('screen-body');
  const all = Array.from(body.querySelectorAll('*')).filter(el => {
    const st = getComputedStyle(el);
    const r = el.getBoundingClientRect();
    return st.display !== 'none' && st.visibility !== 'hidden' && r.width > 0 && r.height > 0;
  });
  const textSizes = [];
  all.forEach(el => {
    const direct = Array.from(el.childNodes).some(n => n.nodeType === 3 && n.textContent.trim());
    if (direct) textSizes.push(Math.round(parseFloat(getComputedStyle(el).fontSize) * 10) / 10);
  });
  const sels = ['.btn', '.icon-btn', '.step-btn', '.seg-item', '.q-chip', '.edit-chip', '.add-btn', '.paste-btn', '.call-btn', '.send-btn', '.next-btn'];
  const touch = [];
  sels.forEach(s => all.filter(el => el.matches(s)).forEach(el => {
    const r = el.getBoundingClientRect();
    touch.push({ cls: s, h: Math.round(r.height * 10) / 10, w: Math.round(r.width * 10) / 10 });
  }));
  return {
    scrollWidth: body.scrollWidth,
    clientWidth: body.clientWidth,
    minFontPx: textSizes.length ? Math.min(...textSizes) : null,
    below12PxCount: textSizes.filter(s => s < 12).length,
    minTouchH: touch.length ? Math.min(...touch.map(t => t.h)) : null,
    touchUnder24Count: touch.filter(t => t.h < 24 || t.w < 24).length,
    touchUnder44Count: touch.filter(t => t.h < 44).map(t => `${t.cls}:${t.h}`).slice(0, 12),
    touchSummary: Object.fromEntries(sels.map(s => [s, [...new Set(touch.filter(t => t.cls === s).map(t => t.h))]])),
    navTitle: (document.querySelector('.nav-title') || {}).textContent || '',
    toasts: window.__toasts || [],
  };
}
"""


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def http(method: str, url: str, body=None, token: str | None = None, admin: bool = False, timeout: float = 20):
    headers = {}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if admin:
        headers["X-Admin-Token"] = ADMIN_TOKEN
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        return json.loads(raw.decode("utf-8")) if raw else {}


def pick_slot(now: dt.datetime) -> tuple[str, str, str]:
    for hour, label in ((9, "09:00–12:00"), (14, "14:00–17:00"), (18, "18:00–20:00")):
        if (now.replace(hour=hour, minute=0, second=0, microsecond=0) > now):
            if hour == 14:
                return now.date().isoformat(), label, "14:00–17:00"
            return now.date().isoformat(), label, label
    nxt = now.date() + dt.timedelta(days=1)
    return nxt.isoformat(), "09:00–12:00", "09:00–12:00"


def seed_via_api(api_base: str) -> dict:
    site_body = {"name": "仓笑", "hours": "8:30–19:30", "addr": "青山区建设一路128号", "phone": "13812345678"}
    http("PUT", f"{api_base}/api/site", site_body, admin=True)
    http("PUT", f"{api_base}/api/user/profile", {"nickname": "王女士", "phone": "13857128890"}, token=USER_TOKEN)
    http("POST", f"{api_base}/api/addresses", {"tag": "家", "text": "阳光花园 3 栋 502 室", "contact_name": "王女士", "phone": "13857128890", "contact": "王女士 13857128890"}, token=USER_TOKEN)
    http("POST", f"{api_base}/api/addresses", {"tag": "父母家", "text": "青山区和平大道 12 号", "contact_name": "王女士", "phone": "13857128890", "contact": "王女士 13857128890"}, token=USER_TOKEN)

    today_body = http("GET", f"{api_base}/api/prices/today")
    by_name = {it["category_name"]: it for it in today_body["items"]}
    paper = by_name["纸板"]["category_id"]
    bottle = by_name["塑料瓶"]["category_id"]
    ac = by_name["旧空调"]["category_id"]
    iron = by_name["废铁"]["category_id"]

    now = dt.datetime.now()
    slot_date, slot_label, prefer_label = pick_slot(now)

    s_cancel = http("POST", f"{api_base}/api/orders", {
        "type": "dropoff", "contact_phone": "13857128890",
        "items": [{"category_id": iron, "weight": "2"}],
    }, token=USER_TOKEN)
    http("POST", f"{api_base}/api/orders/{s_cancel['id']}/cancel", token=USER_TOKEN)

    d_date, d_label, _ = pick_slot(now + dt.timedelta(hours=2))
    s_done = http("POST", f"{api_base}/api/orders", {
        "type": "pickup", "slot_date": d_date, "time_slot": d_label,
        "address": "阳光花园 3 栋 2 单元 502 室", "contact_name": "王女士", "contact_phone": "13857128890",
        "items": [{"category_id": paper, "weight": "12.4"}, {"category_id": bottle, "weight": "3.2"}],
    }, token=USER_TOKEN)
    http("POST", f"{api_base}/api/admin/orders/{s_done['id']}/accept", admin=True)
    settle = http("POST", f"{api_base}/api/settlements", {
        "order_id": s_done["id"],
        "items": [{"category_id": paper, "weight": "12.4"}, {"category_id": bottle, "weight": "3.2"}],
        "method": "wechat_transfer", "discount_amount": "0.32", "idempotency_key": "qa-shot-done-1",
    }, admin=True)
    done_detail = http("GET", f"{api_base}/api/orders/{s_done['id']}", token=USER_TOKEN)
    if not done_detail.get("settled_amount"):
        raise RuntimeError(f"结算后订单未写回 settled_amount: {done_detail}")

    pending_drop = http("POST", f"{api_base}/api/orders", {
        "type": "dropoff", "contact_phone": "13857128890", "contact_name": "王女士",
        "items": [{"category_id": ac, "quantity": 1}],
    }, token=USER_TOKEN)

    s2 = http("POST", f"{api_base}/api/orders", {
        "type": "pickup", "slot_date": slot_date, "time_slot": prefer_label,
        "address": "阳光花园 3 栋 2 单元 502 室", "contact_name": "王女士", "contact_phone": "13857128890",
        "remark": "纸箱已捆好放一楼门口，到了请电话联系",
        "items": [{"category_id": paper, "weight": "12.5"}, {"category_id": bottle, "weight": "3"}],
    }, token=USER_TOKEN)
    http("POST", f"{api_base}/api/admin/orders/{s2['id']}/accept", admin=True)
    time.sleep(1.1)
    print(f"Seeded orders: accepted={s2['id']} pending={pending_drop['id']} done={s_done['id']} cancelled={s_cancel['id']} slot={slot_label} settle_status={settle.get('status')}")
    return {"accepted": s2["id"], "pending": pending_drop["id"], "done": s_done["id"], "cancelled": s_cancel["id"]}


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
        "PYTHONIOENCODING": "utf-8",
    }
    uv_log = open(HARNESS / "dist" / "uvicorn.log", "wb")
    uvicorn = subprocess.Popen(
        [str(VENV_PY), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(api_port)],
        cwd=ROOT / "server", env=env, stdout=uv_log, stderr=subprocess.STDOUT,
    )
    srv_log = open(HARNESS / "dist" / "serve.log", "wb")
    server_proc = None
    all_metrics = {}
    try:
        for _ in range(120):
            try:
                http("GET", f"{api_base}/api/site", timeout=2)
                break
            except Exception:
                time.sleep(0.5)
        else:
            raise RuntimeError("临时后端未就绪")

        ids = seed_via_api(api_base)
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
                url = f"{web_base}/{short}.html" + (f"?{query}" if query else "")
                pg.goto(url, wait_until="networkidle")
                pg.evaluate("() => window.__idle(8000)")
                pg.wait_for_timeout(200)
                return pg

            def shot(pg, rel: str):
                out = QA_DIR / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(out))
                m = pg.evaluate(METRICS_JS)
                all_metrics[rel] = m
                print(f"SHOT {rel}  scrollW={m['scrollWidth']} minFont={m['minFontPx']} minTouchH={m['minTouchH']} nav={m['navTitle']} touchSummary={m['touchSummary']}")

            # m1 首页
            pg = open_page("home")
            shot(pg, "mp-home-u1/m1-home.png")

            # m2 选品（勾选纸板 12.5kg + 塑料瓶 3kg）
            pg = open_page("sell", "mode=door")
            pg.locator(".item-main", has_text="纸板").first.click()
            pg.locator(".item-block", has_text="纸板").locator(".qty-input").fill("12.5")
            pg.locator(".item-main", has_text="塑料瓶").first.click()
            pg.locator(".item-block", has_text="塑料瓶").locator(".qty-input").fill("3")
            pg.wait_for_timeout(150)
            shot(pg, "mp-order-flow-u1/m2-sell-pick.png")

            # m3 确认预约：填地址联系人手机号时段备注
            pg.locator(".next-btn").click()
            pg.wait_for_timeout(150)
            pg.locator('input[placeholder*="小区、楼栋、门牌号"]').fill("阳光花园 3 栋 2 单元 502 室")
            pg.locator('input[placeholder*="联系人"]').fill("王女士")
            pg.locator('input[placeholder*="联系手机号"]').fill("13857128890")
            pg.locator('textarea').first.fill("纸箱已捆好放一楼门口，到了请电话联系")
            pg.evaluate("() => { document.activeElement && document.activeElement.blur(); }")
            print("m3 pre-check errorField:", pg.evaluate("() => window.__page.data.errorField"))
            shot(pg, "mp-order-flow-u1/m3-sell-booking.png")

            # m4 手机号报错：清空手机号提交（点真实提交按钮触发本地校验）
            pg.locator('input[placeholder*="联系手机号"]').fill("")
            pg.locator(".next-btn").click()
            pg.evaluate("() => { document.activeElement && document.activeElement.blur(); }")
            pg.wait_for_timeout(1850)
            err_state = pg.evaluate("() => ({msg: window.__page.data.errorMsg, field: window.__page.data.errorField, sum: window.__page.data.errorSummary})")
            print("m4 error state:", err_state)
            shot(pg, "mp-order-flow-u1/m4-sell-phone-error.png")

            # 送到站第 2 步
            pg2 = open_page("sell", "mode=station")
            pg2.locator(".item-main", has_text="旧空调").first.click()
            pg2.locator(".next-btn").click()
            pg2.wait_for_timeout(150)
            shot(pg2, "mp-order-flow-u1/m3b-sell-station.png")

            # m5 问一问：点欢迎气泡推荐 chip「旧空调报价」+ 再发一条查单「查一下我的订单 <单号>」
            pg = open_page("ask")
            pg.locator(".q-chip", has_text="旧空调报价").click()
            pg.evaluate("() => window.__idle(8000)")
            pg.wait_for_timeout(200)
            # 查单卡（展示带核销码的真实订单）
            acc_no = http("GET", f"{api_base}/api/orders/{ids['accepted']}", token=USER_TOKEN)["order_no"]
            pg.locator(".chat-input").fill(f"查一下我的订单 {acc_no}")
            pg.locator(".send-btn").click()
            pg.evaluate("() => window.__idle(8000)")
            pg.wait_for_timeout(250)
            pg.evaluate("() => { const b = document.getElementById('screen-body'); b.scrollTop = Math.max(0, b.scrollTop - 80); }")
            pg.wait_for_timeout(80)
            shot(pg, "ask-u1/m5-ask.png")

            # m6 订单列表（全部：已接单/待接单/已完成/已取消）
            pg = open_page("orders")
            print("orders card classes:", pg.locator(".order-card, .cancel-row").evaluate_all("els => els.map(e => e.className)"))
            shot(pg, "mp-order-flow-u1/m6-orders-list.png")

            # m6b 订单空态（用无订单的全新 mock 身份真实请求）
            pg = open_page("orders", "token=mock-qa-empty")
            shot(pg, "mp-order-flow-u1/m6b-orders-empty.png")

            # m7 已接单详情（核销码 6 格 + 尾号）
            pg = open_page("order-detail", f"id={ids['accepted']}")
            shot(pg, "mp-order-flow-u1/m7-order-detail-accepted.png")

            # m8 已完成详情 + 抹零明细 + 电子结算单预览与 canvas 保存图片
            pg = open_page("order-detail", f"id={ids['done']}")
            shot(pg, "mp-order-flow-u1/m8-order-detail-done.png")
            pg = open_page("order-detail", f"id={ids['done']}")
            pg.evaluate("() => { document.querySelector('.receipt-paper').scrollIntoView({ block: 'center' }); }")
            pg.wait_for_timeout(100)
            pg.evaluate("() => window.__page.onSaveReceipt()")
            pg.evaluate("() => window.__idle(8000)")
            pg.wait_for_timeout(300)
            data_url = pg.evaluate("() => window.__savedImage")
            if data_url.startswith("data:image/png;base64,"):
                raw_png = base64.b64decode(data_url.split(",", 1)[1])
                rpath = QA_DIR / "mp-order-flow-u1/m8c-saved-receipt-image.png"
                rpath.parent.mkdir(parents=True, exist_ok=True)
                rpath.write_bytes(raw_png)
                print(f"Saved canvas receipt PNG: {len(raw_png)} bytes")
            else:
                print("WARNING: onSaveReceipt 未产出 canvas PNG", data_url[:80])
            pg.evaluate("() => { document.querySelector('.receipt-paper').scrollIntoView({ block: 'center' }); }")
            pg.wait_for_timeout(1700)
            shot(pg, "mp-order-flow-u1/m8b-receipt-preview.png")

            # m9 我的
            pg = open_page("mine")
            shot(pg, "mine-u1/m9-mine.png")

            # m10 登录页正常态（无凭证）
            pg = open_page("login", "token=none&mock=0")
            print("m10 paperPrice:", pg.evaluate("() => window.__page.data.paperPrice"))
            shot(pg, "mp-login-u1/m10-login.png")

            # m10b 登录页真实错误链：mock=0 已切非 mock，走 wx.login→/api/auth/login（临时后端未配微信凭据返回 503）
            pg = open_page("login", "token=none&mock=0")
            pg.locator(".login-btn").click()
            pg.evaluate("() => window.__idle(8000)")
            pg.wait_for_timeout(250)
            login_err = pg.evaluate("() => window.__page.data.loginError")
            print("login persistent error:", login_err)
            if not login_err:
                raise RuntimeError("登录失败未在页面常驻 loginError 呈现")
            shot(pg, "mp-login-u1/m10b-login-error.png")

            ctx.close()
            browser.close()

        (QA_DIR / "harness-metrics.json").write_text(json.dumps(all_metrics, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
        print("CAPTURE_DONE")
        return 0
    finally:
        if server_proc is not None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server_proc.kill()
        uvicorn.terminate()
        try:
            uvicorn.wait(timeout=15)
        except subprocess.TimeoutExpired:
            uvicorn.kill()
            uvicorn.wait(timeout=10)
        uv_log.close()
        srv_log.close()
        # 强删临时库（即使 uvicorn 退出有残留连接也安全 DROP FORCE）
        subprocess.run(
            [str(VENV_PY), str(HARNESS / "seed_demo.py"), "drop", state["url"], state["owner_token"], str(state["owner_oid"])],
            cwd=ROOT, check=False, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        if STATE_FILE.exists():
            STATE_FILE.unlink()


if __name__ == "__main__":
    raise SystemExit(main())
