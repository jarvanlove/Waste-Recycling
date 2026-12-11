# -*- coding: utf-8 -*-
"""0.18.0 管理端经营完善 U1 实拍（需先启动本地 uvicorn :8000 与 Vite :5173）。"""
import pathlib
import sys
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5173"


def shot(page, route: str, actions, rel: str, viewport: dict) -> None:
    page.set_viewport_size(viewport)
    page.goto(f"{BASE}{route}", wait_until="networkidle")
    page.wait_for_timeout(300)
    if actions:
        actions(page)
    out = ROOT / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(out), full_page=True)
    print("shot", rel)


def ledger_filtered(page) -> None:
    page.get_by_role("button", name="近7天", exact=True).click()
    page.get_by_role("button", name="卖货收入", exact=True).click()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(200)


def inventory_open(page) -> None:
    page.locator(".flow-cat-btn").click()
    page.wait_for_timeout(150)


def inventory_filtered(page) -> None:
    page.locator(".flow-cat-btn").click()
    page.get_by_role("option", name="纸板", exact=True).click()
    page.get_by_role("button", name="出库", exact=True).click()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(200)


def desk_edit(page) -> None:
    page.locator(".cat-search").fill("纸")
    page.locator(".cat-item", has_text="纸板").first.click()
    page.locator(".big-input").fill("12.5")
    page.keyboard.press("Enter")
    page.wait_for_timeout(100)
    page.locator(".cat-search").fill("")
    page.locator(".cat-item", has_text="塑料瓶").first.click()
    page.locator(".big-input").fill("3")
    page.keyboard.press("Enter")
    page.wait_for_timeout(100)
    page.locator(".bill-edit", has_text="纸板").click()
    page.locator(".big-input").fill("15.0")
    page.wait_for_timeout(150)


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    shot(page, "/ledger", ledger_filtered, "qa/ledger/impl-ledger-filters.png", {"width": 1440, "height": 900})
    shot(page, "/ledger", ledger_filtered, "qa/ledger/impl-ledger-filters-390.png", {"width": 390, "height": 844})
    shot(page, "/inventory", inventory_open, "qa/inventory/impl-flow-filter-open.png", {"width": 1440, "height": 900})
    shot(page, "/inventory", inventory_filtered, "qa/inventory/impl-flow-filter.png", {"width": 1440, "height": 900})
    shot(page, "/inventory", inventory_filtered, "qa/inventory/impl-flow-filter-390.png", {"width": 390, "height": 844})
    shot(page, "/desk", desk_edit, "qa/admin-desk/impl-desk-search-edit.png", {"width": 1440, "height": 900})
    shot(page, "/desk", desk_edit, "qa/admin-desk/impl-desk-search-edit-390.png", {"width": 390, "height": 844})
    browser.close()
