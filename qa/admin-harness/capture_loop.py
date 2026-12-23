# -*- coding: utf-8 -*-
"""0.25.0 刀 5 管理端实拍与可访问性/溢出/打印指标采集（系统 Python 运行，由 run_loop_qa.py 调起）。"""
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
            const tinyText = [];
            for (const el of document.querySelectorAll('body *')) {
                if (!el.children.length && el.textContent.trim()) {
                    const st = getComputedStyle(el);
                    const r = el.getBoundingClientRect();
                    if (st.display === 'none' || st.visibility === 'hidden' || r.width === 0 || r.height === 0) continue;
                    const fs = parseFloat(st.fontSize);
                    if (fs > 0 && fs < 12) tinyText.push({ text: el.textContent.trim().slice(0, 20), fs });
                }
            }
            const offenders = [];
            for (const el of document.querySelectorAll('body *')) {
                const st = getComputedStyle(el);
                if (st.position === 'fixed' || st.display === 'none' || st.visibility === 'hidden') continue;
                const r = el.getBoundingClientRect();
                if (r.width > 0 && r.right > vw + 1) {
                    offenders.push({ tag: el.tagName, cls: (el.className.baseVal !== undefined ? el.className.baseVal : String(el.className)).slice(0, 60), right: Math.round(r.right), w: Math.round(r.width) });
                }
            }
            const wide = [];
            for (const el of document.querySelectorAll('body *')) {
                const st = getComputedStyle(el);
                if (st.position === 'fixed' || st.display === 'none') continue;
                const r = el.getBoundingClientRect();
                if (r.width > 392) wide.push({ tag: el.tagName, cls: String(el.className.baseVal !== undefined ? el.className.baseVal : el.className).slice(0, 50), w: Math.round(r.width), right: Math.round(r.right) });
            }
            return {
                innerWidth: vw,
                docScrollWidth: docW,
                wideOver392: wide.slice(0, 10),
                overflowOffenders: offenders.slice(0, 12),
                selectCount: document.querySelectorAll('select').length,
                numberInputCount: document.querySelectorAll('input[type="number"]').length,
                searchInputCount: document.querySelectorAll('input[type="search"]').length,
                tinyTextUnder12: tinyText.slice(0, 10),
                urlPath: location.pathname,
            };
        }"""
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--password", required=True)
    ap.add_argument("--session-token", required=True)
    ap.add_argument("--result-json", required=True)
    args = ap.parse_args()

    base = args.base_url
    qa = Path(__file__).resolve().parents[2] / "docs" / "design" / "qa"
    for sub in ("admin-credits-u1", "admin-desk-u1", "inventory-u1", "ledger-u1"):
        (qa / sub).mkdir(parents=True, exist_ok=True)

    D = {"width": 1440, "height": 900}
    M = {"width": 390, "height": 844, "isMobile": True, "hasTouch": True}
    metrics: dict[str, dict] = {}
    checks: dict = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport=D, device_scale_factor=1, permissions=["clipboard-read", "clipboard-write"])
        page = ctx.new_page()
        d_errors = []
        page.on("pageerror", lambda e: d_errors.append(str(e)))

        page.goto(f"{base}/login", wait_until="networkidle")
        page.fill("#admin-password", args.password)
        page.click("button.login-btn")
        page.wait_for_url(lambda u: "/login" not in u, timeout=10000)
        page.wait_for_load_state("networkidle")

        # ---- 1. 欠款管理 /credits ----
        page.goto(f"{base}/credits", wait_until="networkidle")
        page.wait_for_selector(".cr-cust", timeout=8000)
        page.locator(".cr-cust", has_text="张大姐").first.click()
        page.wait_for_selector("text=张大姐 往来账本", timeout=8000)
        page.wait_for_timeout(250)
        checks["sidebarCreditBadge"] = page.locator(".nav-badge").inner_text() if page.locator(".nav-badge").count() else None
        page.screenshot(path=str(qa / "admin-credits-u1" / "a7-credits.png"))
        metrics["d_credits"] = page_metrics(page)

        # 超还内联拦截
        page.fill('input[aria-label="还款金额"]', "9999")
        page.wait_for_timeout(150)
        checks["overpayErrorText"] = page.locator(".cr-err").inner_text() if page.locator(".cr-err").count() else ""
        page.screenshot(path=str(qa / "admin-credits-u1" / "a7b-credits-overpay.png"))
        # 有效还款提交
        page.fill('input[aria-label="还款金额"]', "10")
        page.locator(".repay-btn").click()
        page.wait_for_selector(".u-banner-ok[role='status']", timeout=8000)
        page.wait_for_timeout(300)
        checks["repayNotice"] = page.inner_text(".u-banner-ok[role='status']")
        page.screenshot(path=str(qa / "admin-credits-u1" / "a7c-credits-repaid.png"))

        # ---- 2. 称重台赊账 + 小票打印 ----
        page.goto(f"{base}/desk", wait_until="networkidle")
        page.wait_for_selector(".weigh-col .big-input", timeout=8000)
        page.fill('input[aria-label="散客称呼"]', "赵大叔")
        page.fill('input[aria-label="散客手机号"]', "13755556666")
        page.locator(".weigh-col .big-input").fill("8")
        page.locator(".weigh-col .add-btn").click()
        page.locator(".cols .radio-item", has_text="赊账挂账").first.click()
        page.wait_for_timeout(150)
        page.screenshot(path=str(qa / "admin-desk-u1" / "a5c-desk-credit-1440.png"))
        metrics["d_desk_credit"] = page_metrics(page)
        page.locator(".cols .pay-btn").click()
        page.wait_for_selector(".paid-box .receipt-paper", timeout=10000)
        checks["creditReceiptTitle"] = page.locator(".paid-title").first.inner_text()
        page.locator(".receipt-preview").first.scroll_into_view_if_needed()
        page.wait_for_timeout(200)
        page.screenshot(path=str(qa / "admin-desk-u1" / "a9-desk-credit-receipt-1440.png"))
        # 验证按钮绑定 window.print 且打印媒体只出 80mm 小票
        page.evaluate("() => { window.__printed = 0; window.print = () => { window.__printed += 1; }; }")
        page.locator(".print-btn").first.click()
        checks["printButtonInvokesWindowPrint"] = page.evaluate("() => window.__printed === 1")
        page.emulate_media(media="print")
        page.wait_for_timeout(200)
        checks["printMediaInfo"] = page.evaluate(
            """() => {
                const area = document.querySelector('.print-only-area');
                const r = area.getBoundingClientRect();
                const side = document.querySelector('.side');
                return {
                    areaWidthPx: Math.round(r.width),
                    areaVisible: getComputedStyle(area).display !== 'none',
                    paperVisible: getComputedStyle(area.querySelector('.receipt-paper')).visibility === 'visible',
                    sideDisplay: side ? getComputedStyle(side).display : 'missing',
                    docScrollWidth: document.documentElement.scrollWidth,
                };
            }"""
        )
        page.locator('.print-only-area .receipt-paper').screenshot(path=str(qa / "admin-desk-u1" / "a9-print-80mm.png"))
        page.emulate_media(media="screen")

        # ---- 3. 混装一口价模式 ----
        page.locator(".desk-desktop .again-btn").first.click()
        page.wait_for_selector('.mode-seg .mode-btn:not([disabled])')
        page.locator(".mode-seg .mode-btn", has_text="混装一口价").first.click()
        page.wait_for_selector('.mixed-desktop input[aria-label="混装总重量"]')
        page.locator('.mixed-desktop input[aria-label="混装总重量"]').fill("33.33")
        page.locator('.mixed-desktop input[aria-label="混装一口价金额"]').fill("66.66")
        page.locator('.mixed-desktop button.u-chip:has-text("抹到整元")').click()
        page.wait_for_timeout(150)
        page.screenshot(path=str(qa / "admin-desk-u1" / "a5m-mixed-desk-1440.png"))
        metrics["d_desk_mixed"] = page_metrics(page)
        page.locator('.mixed-desktop button.pay-btn:has-text("确认付款并入混装批次")').click()
        page.wait_for_selector(".mixed-desktop .paid-box .receipt-paper", timeout=10000)
        checks["mixedReceiptOrderNo"] = page.locator(".mixed-desktop .paid-detail").inner_text()
        page.locator(".mixed-desktop .receipt-preview").scroll_into_view_if_needed()
        page.wait_for_timeout(200)
        page.screenshot(path=str(qa / "admin-desk-u1" / "a5m2-mixed-receipt-1440.png"))

        # ---- 4. 库存混装批次与拆包抽屉 ----
        page.goto(f"{base}/inventory", wait_until="networkidle")
        page.wait_for_selector(".mb-card", timeout=8000)
        page.locator(".mb-section").scroll_into_view_if_needed()
        page.evaluate("() => window.scrollTo(0, 0)")
        page.wait_for_timeout(150)
        page.screenshot(path=str(qa / "inventory-u1" / "a8a-inventory-batches-1440.png"))
        metrics["d_inventory_batches"] = page_metrics(page)
        total_w_before = page.locator(".sum-cell").nth(1).inner_text()

        # 对剩余 8kg 的批次做拆包：先键盘选品类 5kg，再改 7.7kg 勾尾差完结
        page.locator(".mb-card", has_text="剩余 8.00 kg").first.locator(".mb-sort-btn").click()
        page.wait_for_selector('[role="dialog"]')
        page.locator(".sort-cat-btn").first.click()
        page.wait_for_selector('.sort-cat-menu [role="option"]')
        page.locator(".sort-cat-menu [role='option']").first.focus()
        page.keyboard.press("ArrowDown")
        page.keyboard.press("ArrowDown")
        focused_opt = page.evaluate("() => document.activeElement ? document.activeElement.textContent : ''")
        page.keyboard.press("Enter")
        page.wait_for_timeout(100)
        chosen_after_keys = page.locator(".sort-cat-btn").first.inner_text()
        checks["sortListboxKeyboardSelection"] = {"focusedOpt": focused_opt, "chosen": chosen_after_keys}
        # 若 ArrowDown 两次仍在首项之外即改变；再补点一次确保选中具体品类
        if "选择品类" in chosen_after_keys:
            page.locator(".sort-cat-btn").first.click()
            page.locator('.sort-cat-menu [role="option"]').first.click()
        # 第一步：拆出 5kg（无尾差损耗）验证库存净重严格守恒
        page.locator('input[aria-label="第1行拆出重量"]').fill("5")
        page.wait_for_timeout(100)
        page.screenshot(path=str(qa / "inventory-u1" / "a8b-sort-drawer-1440.png"))
        metrics["d_sort_drawer"] = page_metrics(page)
        # 超拆提示
        page.locator('input[aria-label="第1行拆出重量"]').fill("99")
        page.wait_for_timeout(100)
        checks["sortOverDrawDisabled"] = page.locator(".sort-confirm").is_disabled()
        page.locator('input[aria-label="第1行拆出重量"]').fill("5")
        page.locator(".sort-confirm").click()
        page.wait_for_selector('[role="dialog"]', state="detached", timeout=8000)
        page.wait_for_timeout(400)
        total_w_mid = page.locator(".sum-cell").nth(1).inner_text()
        checks["inventoryTotalWeightConserved"] = {"before": total_w_before, "afterSort5kg": total_w_mid, "equal": total_w_before == total_w_mid}
        # 第二步：剩余 3kg 拆 2.7kg 留 0.3kg 尾差按损耗完结
        page.locator(".mb-card", has_text="剩余 3.00 kg").first.locator(".mb-sort-btn").click()
        page.wait_for_selector('[role="dialog"]')
        page.locator(".sort-cat-btn").first.click()
        page.locator('.sort-cat-menu [role="option"]').first.click()
        page.locator('input[aria-label="第1行拆出重量"]').fill("2.7")
        page.wait_for_selector(".sort-check", timeout=3000)
        page.locator(".sort-check").click()
        page.wait_for_timeout(150)
        page.screenshot(path=str(qa / "inventory-u1" / "a8c-sort-loss-close-1440.png"))
        page.locator(".sort-confirm").click()
        page.wait_for_selector('[role="dialog"]', state="detached", timeout=8000)
        page.wait_for_selector(".mb-banner[role='status']", timeout=8000)
        page.wait_for_timeout(300)
        total_w_after = page.locator(".sum-cell").nth(1).inner_text()
        checks["inventoryAfterLossClose"] = {"beforeLoss": total_w_mid, "afterLoss": total_w_after}
        checks["sortCloseNotice"] = page.locator(".mb-banner").inner_text()
        page.screenshot(path=str(qa / "inventory-u1" / "a8d-inventory-after-sort.png"))

        # ---- 5. 流水账 ----
        page.goto(f"{base}/ledger", wait_until="networkidle")
        page.wait_for_selector(".cash-sum-bar", timeout=8000)
        page.wait_for_timeout(200)
        page.screenshot(path=str(qa / "ledger-u1" / "a10-ledger-credit-repay-1440.png"))
        metrics["d_ledger"] = page_metrics(page)
        page.locator('.seg-group[aria-label="流水类型"] .seg-btn', has_text="还款销账").click()
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(200)
        types = page.locator(".tr:not(.tr-head) .c-type").all_inner_texts()
        checks["repayTabAllRepayType"] = len(types) > 0 and all(t == "还款销账" for t in types)
        page.screenshot(path=str(qa / "ledger-u1" / "a10b-ledger-repay-tab-1440.png"))
        page.locator('.seg-group[aria-label="流水类型"] .seg-btn', has_text="赊账挂账").click()
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(200)
        badge_cnt = page.locator(".credit-badge").count()
        row_cnt = page.locator(".tr:not(.tr-head)").count()
        checks["creditTabBadgesMatchRows"] = {"badges": badge_cnt, "rows": row_cnt, "match": badge_cnt > 0 and badge_cnt == row_cnt}
        page.screenshot(path=str(qa / "ledger-u1" / "a10c-ledger-credit-tab-1440.png"))

        # ---- 6. 手机端 390×844 ----
        mctx = browser.new_context(viewport=M, device_scale_factor=1, is_mobile=True, has_touch=True)
        mctx.add_init_script(
            f"sessionStorage.setItem('admin_session', {json.dumps(args.session_token)}); sessionStorage.setItem('admin_session_expires_at', String(Date.now() + 3600000));"
        )
        mp = mctx.new_page()
        m_errors = []
        mp.on("pageerror", lambda e: m_errors.append(str(e)))

        mp.goto(f"{base}/credits", wait_until="networkidle")
        mp.wait_for_selector(".cr-cust", timeout=8000)
        mp.wait_for_timeout(200)
        mp.screenshot(path=str(qa / "admin-credits-u1" / "a7m-credits-top-390.png"))
        metrics["m_credits_top"] = page_metrics(mp)
        mp.locator(".repay-card").scroll_into_view_if_needed()
        mp.wait_for_timeout(200)
        mp.screenshot(path=str(qa / "admin-credits-u1" / "a7m2-credits-repay-390.png"))
        metrics["m_credits_repay"] = page_metrics(mp)

        mp.goto(f"{base}/desk", wait_until="networkidle")
        mp.locator(".mob-mode-seg .mode-btn", has_text="混装一口价").click()
        mp.wait_for_selector(".mixed-mob")
        mp.locator('.mixed-mob input[aria-label="混装总重量"]').fill("20")
        mp.locator('.mixed-mob input[aria-label="混装一口价金额"]').fill("66.66")
        mp.wait_for_timeout(150)
        mp.screenshot(path=str(qa / "admin-desk-u1" / "a5m-mixed-desk-390.png"))
        metrics["m_desk_mixed"] = page_metrics(mp)

        # 手机品类赊账 + 手机小票回执
        mp.locator(".mob-mode-seg .mode-btn", has_text="按品类称重").click()
        mp.wait_for_selector(".mob-weigh .big-input")
        mp.locator(".mob-weigh .big-input").fill("6")
        mp.locator('.mob-weigh button:has-text("加入明细")').click()
        mp.locator(".mob-bill-toggle").click()
        mp.locator('.mob-bill-sheet .radio-item', has_text="赊账挂账").click()
        mp.locator('input[aria-label="散客手机号"]').fill("13822223333")
        mp.wait_for_timeout(150)
        mp.screenshot(path=str(qa / "admin-desk-u1" / "a5m-bill-credit-390.png"))
        metrics["m_desk_credit_sheet"] = page_metrics(mp)
        mp.locator(".mob-pay-bar .mob-pay-btn").click()
        mp.wait_for_selector(".desk-mobile .paid-box .receipt-paper", timeout=10000)
        mp.locator(".desk-mobile .paid-box").scroll_into_view_if_needed()
        mp.wait_for_timeout(200)
        mp.screenshot(path=str(qa / "admin-desk-u1" / "a9m-credit-receipt-390.png"))
        metrics["m_desk_paid"] = page_metrics(mp)

        mp.goto(f"{base}/inventory", wait_until="networkidle")
        mp.wait_for_selector(".mb-card", timeout=8000)
        mp.locator(".mb-section").scroll_into_view_if_needed()
        mp.wait_for_timeout(200)
        mp.screenshot(path=str(qa / "inventory-u1" / "a8m-batches-390.png"))
        metrics["m_inventory_batches"] = page_metrics(mp)
        mp.locator(".mb-sort-btn:not([disabled])").first.click()
        mp.wait_for_selector('[role="dialog"]')
        mp.locator(".sort-cat-btn").first.click()
        mp.locator('.sort-cat-menu [role="option"]').first.click()
        mp.locator('input[aria-label="第1行拆出重量"]').fill("3.5")
        mp.wait_for_timeout(150)
        mp.screenshot(path=str(qa / "inventory-u1" / "a8m2-sort-drawer-390.png"))
        metrics["m_sort_drawer"] = page_metrics(mp)
        mp.keyboard.press("Escape")
        mp.wait_for_timeout(150)
        checks["mobileSortDrawerEscCloses"] = mp.locator('[role="dialog"]').count() == 0

        mp.goto(f"{base}/ledger", wait_until="networkidle")
        mp.wait_for_selector(".cash-sum-bar", timeout=8000)
        mp.wait_for_timeout(200)
        mp.screenshot(path=str(qa / "ledger-u1" / "a10m-ledger-390.png"))
        metrics["m_ledger"] = page_metrics(mp)

        checks["desktopPageErrors"] = d_errors
        checks["mobilePageErrors"] = m_errors
        browser.close()

    Path(args.result_json).write_text(json.dumps({"metrics": metrics, "checks": checks}, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    print("METRICS SUMMARY")
    for k, m in metrics.items():
        print(k, "sw=", m["docScrollWidth"], "iw=", m["innerWidth"], "sel/num/search=", (m["selectCount"], m["numberInputCount"], m["searchInputCount"]), "tiny=", m["tinyTextUnder12"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
