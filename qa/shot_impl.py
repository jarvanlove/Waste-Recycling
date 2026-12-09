# -*- coding: utf-8 -*-
# 逐页截图：实现预览 + 原型，375x812 视口，整页高度
import pathlib
from playwright.sync_api import sync_playwright

W, H = 375, 812
root = pathlib.Path(__file__).resolve().parent.parent
jobs = [
    ("qa/prices-rework/mp-home-preview.html", "shots/impl-home.png"),
    ("qa/orders-flow/sell-preview.html", "shots/impl-sell.png"),
    ("qa/orders-flow/orders-preview.html", "shots/impl-orders.png"),
    ("qa/orders-flow/detail-preview.html", "shots/impl-detail.png"),
    ("qa/mine/mine-preview.html", "shots/impl-mine.png"),
    ("qa/ask/ask-preview.html", "shots/impl-ask.png"),
    ("design-demos/dir-1-mp-pages.html", "shots/proto-board.png"),
]

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": W, "height": H})
    for src, out in jobs:
        page.goto((root / src).as_uri())
        page.wait_for_timeout(400)
        page.screenshot(path=str(root / out), full_page=True)
        print("shot", out)
    browser.close()
