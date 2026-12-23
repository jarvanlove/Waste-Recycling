# Visual QA Report: admin-orders-u1

## Verdict

- Task: 管理端订单看板与历史订单（0.26.0 UX 全量修复）
- Release: **Pass**
- Reviewed viewports and states: 1440×900（看板视图 / 历史订单 / 改期弹窗）与 390×844（手机看板）

## P0

- None

## P1

- None

## P2

- None

## Evidence Reviewed

- Approved design sources: `design-demos/polish-v1/admin.html`、`design-demos/direction-approved.md`（`dir-1-liubai-trust` baseline 不变）
- Browser screenshots: `docs/design/qa/admin-orders-u1/026-orders-board-1440.png`、`026-orders-history-1440.png`、`026-orders-reslot-modal-1440.png`、`026-orders-390.png`
- Accessibility evidence: `docs/design/qa/admin-orders-u1/visual-qa.md`、`docs/design/qa/admin-orders-u1/accessibility.md`
- 几何与交互实测：切换 tab H1 恒为「订单看板」且 tab x 坐标 531→531 不变；历史日期输入 `20261209` 掩码为 `2026-12-09`；改期弹窗输入 `20261228` 为 `2026-12-28` 且快捷日期高亮残留 0；看板无 `···` 截断单号与「设时间」小胶囊；0 `<12px` 文字、0 横向溢出、0 原生 select/number/search、0 pageerror。

## Required Follow-up

- None
