# Visual QA Report: inventory-u1

## Verdict

- Task: 库存模块：汇总三格+按大类结余表+最近入库流水
- Release: Pass with approved exception（无高保真原型基线，2026-12-08 用户裁定为有意差异；对照源 = dir-1 语言 + LedgerView 既有块）
- Reviewed viewports and states: 1440×900 default（真实数据态，Playwright 截图）；空态/错误态由 vitest 覆盖（mock 断言）；loading 沿用既有页面惯例（数据到达前不渲染表区）

## P0

- None

## P1

- None

## P2

- 无原型基线：dir-1-admin 五模块无库存页，版式为推导实现（非逐像素对照）。已在 UI_CONTRACT Project Facts 登记，防止后续被判偏差。
- 按件品类（台）在开发库真实数据中暂无样本，截图只覆盖按重（kg）数据态；按件行显示由 vitest 断言（"1 台"、不出现 "0.00 kg"）。

## Evidence Reviewed

- Approved design sources: design-demos/dir-1-admin.html（设计语言）+ admin/src/views/LedgerView.vue（版式基板）+ admin/src/styles/tokens.css（token）
- Browser screenshots: qa/inventory/impl-inventory.png（uvicorn 8000 + vite 5173 真实数据）
- Accessibility evidence: qa/inventory/accessibility.md

## Required Follow-up

- 无
