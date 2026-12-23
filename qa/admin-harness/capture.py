# -*- coding: utf-8 -*-
"""刀 4 管理端 Playwright 实拍与可访问性/交互指标采集（系统 Python 运行，由 run_admin_qa.py 调起）。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


def page_metrics(page) -> dict:
    return page.evaluate(
        """() => {
            const vw = window.innerWidth;
            const docW = document.documentElement.scrollWidth;
            const bodyW = document.body ? document.body.scrollWidth : 0;
            const tinyText = [];
            for (const el of document.querySelectorAll('body *')) {
                if (!el.children.length && el.textContent.trim()) {
                    const r = el.getBoundingClientRect();
                    if (r.width === 0 || r.height === 0) continue;
                    const fs = parseFloat(getComputedStyle(el).fontSize);
                    if (fs > 0 && fs < 12) tinyText.push({ text: el.textContent.trim().slice(0, 20), fs });
                }
            }
            return {
                innerWidth: vw,
                docScrollWidth: docW,
                bodyScrollWidth: bodyW,
                selectCount: document.querySelectorAll('select').length,
                numberInputCount: document.querySelectorAll('input[type="number"]').length,
                searchInputCount: document.querySelectorAll('input[type="search"]').length,
                tinyTextUnder12: tinyText.slice(0, 10),
                overflowOffenders: docW > vw ? Array.from(document.querySelectorAll('body *')).filter(el => {
                    const r = el.getBoundingClientRect();
                    return r.width > 0 && r.right > vw + 1;
                }).slice(0, 8).map(el => ({ tag: el.tagName, cls: String(el.className).slice(0, 60), right: Math.round(el.getBoundingClientRect().right), w: Math.round(el.getBoundingClientRect().width) })) : [],
                urlPath: location.pathname + location.search,
            };
        }"""
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--password", required=True)
    ap.add_argument("--session-token", required=True)
    ap.add_argument("--seed-info", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--result-json", required=True)
    args = ap.parse_args()

    base = args.base_url
    repo = Path(args.repo)
    qa = repo / "docs" / "design" / "qa"
    for sub in ("admin-login-u1", "admin-desk-u1", "prices-admin-u1", "settings-u1", "settings-llm-u1", "admin-mobile-390"):
        (qa / sub).mkdir(parents=True, exist_ok=True)

    D = {"width": 1440, "height": 900}
    M = {"width": 390, "height": 844, "isMobile": True, "hasTouch": True}
    metrics: dict[str, dict] = {}
    checks: dict = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        # ============ 桌面端：未登录 → 登录 → 各业务页 ============
        ctx = browser.new_context(viewport=D, device_scale_factor=1, permissions=["clipboard-read", "clipboard-write"])
        page = ctx.new_page()
        errors_console = []
        page.on("pageerror", lambda e: errors_console.append(str(e)))

        page.goto(f"{base}/orders", wait_until="networkidle")
        checks["unauthRedirectedToLogin"] = "/login" in page.url and "redirect=" in page.url
        page.wait_for_timeout(300)
        page.screenshot(path=str(qa / "admin-login-u1" / "a1-login.png"))
        metrics["d_login_clean"] = page_metrics(page)

        # 输错密码 → 真实 401 常驻错误卡
        page.fill("#admin-password", "wrong-password-qa")
        page.click("button.login-btn")
        page.wait_for_selector('[role="alert"]', timeout=5000)
        checks["loginError401Text"] = page.inner_text('[role="alert"]')
        page.wait_for_timeout(200)
        page.screenshot(path=str(qa / "admin-login-u1" / "a1b-login-error.png"))
        metrics["d_login_error"] = page_metrics(page)

        # 眼睛切换密码可见性
        page.click('button[aria-label="显示密码"]')
        checks["passwordEyeToggleText"] = page.get_attribute("#admin-password", "type") == "text"
        page.click('button[aria-label="隐藏密码"]')

        # 正确密码登录（走真实后端会话签发）
        page.fill("#admin-password", args.password)
        page.click("button.login-btn")
        page.wait_for_url(lambda u: u.rstrip("/").endswith("/orders") and "/login" not in u, timeout=10000)
        page.wait_for_load_state("networkidle")
        session_stored = page.evaluate("() => Boolean(sessionStorage.getItem('admin_session'))")
        checks["sessionTokenInSessionStorage"] = session_stored
        checks["redirectedBackToOrders"] = page.url.rstrip("/").endswith("/orders")
        page.wait_for_timeout(400)

        # 看板
        page.screenshot(path=str(qa / "admin-desk-u1" / "a2-orders-board.png"))
        metrics["d_orders_board"] = page_metrics(page)
        # 复制手机号
        page.locator('button[aria-label^="复制手机号"]').first.click()
        page.wait_for_timeout(300)
        checks["copyPhoneNoticeVisible"] = "已复制手机号" in page.inner_text("body")

        # 改期弹窗 + listbox 键盘导航
        page.locator(".kcard button:has-text('改时间')").first.click()
        page.wait_for_selector('[role="listbox"]')
        page.locator(".q-day", has_text="明天").first.click()
        page.wait_for_timeout(150)
        lb = page.locator('[role="listbox"]')
        lb.focus()
        sel_before = page.evaluate('() => document.querySelector("[role=listbox]").getAttribute("aria-activedescendant")')
        page.keyboard.press("ArrowDown")
        page.keyboard.press("ArrowDown")
        sel_after = page.evaluate('() => document.querySelector("[role=listbox]").getAttribute("aria-activedescendant")')
        checks["reslotListboxKeyboardNavigates"] = sel_before != sel_after and sel_after is not None
        checks["reslotListboxOptionCount"] = page.locator('[role="listbox"] [role="option"]').count()
        page.screenshot(path=str(qa / "admin-desk-u1" / "a3-reslot-modal.png"))
        metrics["d_reslot_modal"] = page_metrics(page)
        page.keyboard.press("Escape")
        page.wait_for_timeout(250)
        checks["reslotEscCloses"] = page.locator('[role="listbox"]').count() == 0

        # 历史订单 tab + 详情展开 + CSV 导出
        page.click('[role="tab"]:has-text("历史订单")')
        page.wait_for_load_state("networkidle")
        page.locator('button:has-text("详情")').first.click()
        page.wait_for_timeout(300)
        page.screenshot(path=str(qa / "admin-desk-u1" / "a4-history.png"))
        metrics["d_history"] = page_metrics(page)
        try:
            with page.expect_download(timeout=10000) as dl_info:
                page.click("button.export-btn")
            dl = dl_info.value
            p_dl = dl.path()
            csv_bytes = Path(p_dl).read_bytes()
            checks["csvDownloadSuggestedName"] = dl.suggested_filename
            checks["csvDownloadBytes"] = len(csv_bytes)
            checks["csvHasBOM"] = csv_bytes.startswith(b"\xef\xbb\xbf")
            checks["csvLineCount"] = len(csv_bytes.decode("utf-8-sig").splitlines())
        except Exception as e:
            checks["csvExportError"] = str(e)

        # 称重结算台（从看板点「去称重结算」跳入关联预载）
        page.goto(f"{base}/orders", wait_until="networkidle")
        page.locator('button:has-text("去称重结算")').first.click()
        page.wait_for_url("**/desk?order=*", timeout=8000)
        page.wait_for_selector(".cust-card", timeout=8000)
        page.wait_for_timeout(400)
        # 抹零 chip 与议价说明
        page.locator('button.d-chip:has-text("抹到整元")').first.click()
        page.fill('.bill-card .remark-input', "纸箱淋湿了一点，给客户抹到整元")
        page.wait_for_timeout(250)
        page.screenshot(path=str(qa / "admin-desk-u1" / "a5-desk.png"))
        metrics["d_desk_preloaded"] = page_metrics(page)
        checks["deskNoNativeSpinnerDesktop"] = metrics["d_desk_preloaded"]["numberInputCount"] == 0

        # 真实提交确认付款（验证抹零后端入账与回执）
        page.locator('.bill-card button.pay-btn').click()
        page.wait_for_selector('.paid-box .paid-title', timeout=10000)
        page.wait_for_timeout(300)
        checks["realSettlementReceiptText"] = page.inner_text(".paid-box")
        page.screenshot(path=str(qa / "admin-desk-u1" / "a5b-desk-paid.png"))

        # 今日价目：行内改价多行 → 截图 → 保存即生效
        page.goto(f"{base}/prices", wait_until="networkidle")
        inputs = page.locator("input.price-inline-input")
        for i in range(3):
            old = float(inputs.nth(i).input_value() or "1.00")
            inputs.nth(i).fill(f"{old + 0.1:.2f}")
        page.wait_for_timeout(200)
        checks["pricesModifiedCountBeforeSave"] = page.locator("tr.row-mod").count()
        page.screenshot(path=str(qa / "prices-admin-u1" / "a6-prices-inline.png"))
        metrics["d_prices_modified"] = page_metrics(page)
        page.click("button.save-all-btn")
        page.wait_for_selector('.u-banner-ok[role="status"]', timeout=10000)
        page.wait_for_timeout(300)
        checks["pricesSavedNotice"] = page.inner_text('.u-banner-ok[role="status"]')
        checks["pricesRowModClearedAfterSave"] = page.locator("tr.row-mod").count() == 0
        checks["publishButtonAbsent"] = page.locator('button:has-text("发布今日价目")').count() == 0
        page.screenshot(path=str(qa / "prices-admin-u1" / "a6b-prices-saved.png"))

        # 设置：统一按钮 + 品类单位自绘 listbox + LLM 区
        page.goto(f"{base}/settings", wait_until="networkidle")
        page.screenshot(path=str(qa / "settings-u1" / "s1-settings-top.png"))
        metrics["d_settings_top"] = page_metrics(page)
        unit_row = page.locator('.tr:has-text("按件")').first
        unit_row.locator('button:has-text("编辑")').click()
        page.wait_for_selector(".unit-listbox-btn")
        page.click(".unit-listbox-btn")
        page.wait_for_selector('.unit-listbox [role="option"]')
        checks["unitListboxHas5Presets"] = page.locator('.unit-listbox [role="option"]').count() == 5
        page.screenshot(path=str(qa / "settings-u1" / "s2-settings-unit-listbox.png"))
        page.click('.unit-listbox [role="option"] >> nth=0')
        page.click('.modal-box button:has-text("取消")')
        page.wait_for_timeout(200)
        llm_head = page.locator('.section-head:has-text("问一问引擎")')
        llm_head.scroll_into_view_if_needed()
        page.wait_for_timeout(200)
        page.screenshot(path=str(qa / "settings-llm-u1" / "s3-settings-llm.png"))
        metrics["d_settings_llm"] = page_metrics(page)

        # 中屏（平板/窄窗口 820px）抽屉测试
        page.set_viewport_size({"width": 820, "height": 1000})
        page.wait_for_timeout(200)
        page.click('button[aria-label="展开导航菜单"]')
        page.wait_for_timeout(200)
        checks["tabletDrawerOpens"] = page.locator(".drawer-mask").is_visible()
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        checks["tabletDrawerEscCloses"] = not page.locator(".drawer-mask").is_visible()
        page.click('button[aria-label="展开导航菜单"]')
        page.wait_for_timeout(200)
        page.screenshot(path=str(qa / "admin-desk-u1" / "a820-drawer-open.png"))
        page.click(".drawer-mask", position={"x": 600, "y": 500})
        page.wait_for_timeout(200)
        checks["tabletDrawerMaskCloses"] = not page.locator(".drawer-mask").is_visible()

        # 退出登录弹窗与确认登出
        page.set_viewport_size(D)
        page.wait_for_timeout(150)
        page.locator('button:has-text("退出登录")').first.click()
        page.wait_for_selector('text=确认退出登录', timeout=5000)
        page.screenshot(path=str(qa / "admin-login-u1" / "a4-logout-confirm.png"))
        # 确认弹窗里确认按钮（弹窗内按钮）
        page.locator('.logout-modal button:has-text("确认退出")').click()
        page.wait_for_url("**/login**", timeout=8000)
        checks["logoutClearsSessionAndReturnsLogin"] = page.evaluate("() => sessionStorage.getItem('admin_session') === null")

        # ============ 手机端 390×844 ============
        mctx = browser.new_context(viewport=M, device_scale_factor=1, is_mobile=True, has_touch=True)
        mctx.add_init_script(
                f"sessionStorage.setItem('admin_session', {json.dumps(args.session_token)}); sessionStorage.setItem('admin_session_expires_at', String(Date.now() + 3600000));"
        )
        mp = mctx.new_page()
        mp_errors = []
        mp.on("pageerror", lambda e: mp_errors.append(str(e)))

        # 390 登录页（新 context 无 token）
        mctx_anon = browser.new_context(viewport=M, device_scale_factor=1, is_mobile=True, has_touch=True)
        mp_anon = mctx_anon.new_page()
        mp_anon.goto(f"{base}/login", wait_until="networkidle")
        mp_anon.screenshot(path=str(qa / "admin-login-u1" / "a1m-login-390.png"))
        metrics["m_login"] = page_metrics(mp_anon)
        mctx_anon.close()

        mobile_routes = [
            ("m_orders", "/orders", "admin-desk-u1/a2m-orders-390.png"),
            ("m_desk_top", f"/desk?order={json.loads(args.seed_info)['deskMobileOrderId']}", "admin-desk-u1/a5m-desk-top-390.png"),
            ("m_prices", "/prices", "prices-admin-u1/a6m-prices-390.png"),
            ("m_settings", "/settings", "settings-u1/s1m-settings-390.png"),
            ("m_inventory_ref", "/inventory", "admin-mobile-390/inventory-390.png"),
            ("m_ledger_ref", "/ledger", "admin-mobile-390/ledger-390.png"),
        ]
        for key, route, rel in mobile_routes:
            mp.goto(f"{base}{route}", wait_until="networkidle")
            mp.wait_for_timeout(350)
            mp.screenshot(path=str(qa / rel))
            metrics[key] = page_metrics(mp)
            # 抽屉打开态截图：核对侧栏按钮可用（如 /orders 移动汉堡按钮）
            if key == "m_orders":
                mp.click('button[aria-label="展开导航菜单"]')
                mp.wait_for_timeout(250)
                mp.screenshot(path=str(qa / "admin-desk-u1" / "a2m-drawer-390.png"))
                mp.keyboard.press("Escape")
                mp.wait_for_timeout(200)
                checks["mobileDrawerEscCloses"] = mp.locator(".drawer-mask").count() == 0 or not mp.locator(".drawer-mask").is_visible()

            if key == "m_desk_top":
                mp.click(".mob-bill-toggle")
                mp.wait_for_timeout(200)
                mp.locator(".mob-bill-sheet").scroll_into_view_if_needed()
                mp.wait_for_timeout(150)
                mp.screenshot(path=str(qa / "admin-desk-u1" / "a5m-desk-bill-390.png"))
                checks["mDeskBillSheetOpens"] = mp.locator(".mob-bill-sheet").is_visible()
                mp.click(".mob-bill-toggle")

            if key == "m_prices":
                mi = mp.locator("input.price-inline-input")
                mi.nth(0).fill(f"{float(mi.nth(0).input_value() or 1) + 0.1:.2f}")
                mp.wait_for_timeout(150)
                mp.screenshot(path=str(qa / "prices-admin-u1" / "a6m-prices-390-modified.png"))

        # 手机历史卡片视图
        mp.goto(f"{base}/orders", wait_until="networkidle")
        mp.click('[role="tab"]:has-text("历史订单")')
        mp.wait_for_load_state("networkidle")
        mp.wait_for_timeout(300)
        mp.screenshot(path=str(qa / "admin-desk-u1" / "a4m-history-390.png"))
        metrics["m_history"] = page_metrics(mp)

        checks["desktopPageErrors"] = errors_console
        checks["mobilePageErrors"] = mp_errors
        browser.close()

    result = {"metrics": metrics, "checks": checks}
    Path(args.result_json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.result_json).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
