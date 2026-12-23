# Visual QA Report: mine-u1（0.25.0 增量：我的欠款）

## Verdict
- Release: **Pass**
- 环境：隔离临时 PostgreSQL 库 + 真实 uvicorn + 小程序真实 WXML/WXSS/JS 浏览器托架，375×812 实拍。账号 `mock-qa-demo`（王女士）真实发生两笔赊账挂账并部分还款 `¥10.00`。

## Golden 对照与增量设计
- 保留 Golden `m9.png` 的头像资料卡、联系仓笑站点卡（一键拨打/地图导航）、收货地址、结算记录与退出登录骨架。
- 在个人资料下方新增「我的欠款」卡（沿用纸白圆角卡 + 衬线金额 + 松绿/赭色语义 token，无新增杂色）：
  - 折叠态（`m9b-mine-credit-collapsed.png`）：显示「我的欠款」「有未结欠款，请与站长线下结清」、右侧赭色大字 `¥6.00` 与「往来明细」。
  - 展开态（`m9c-mine-credit-expanded.png`）：常驻说明「赊账与还款由站长记账，本页仅作核对展示，不支持线上付款」+ 倒序流水 3 条（还款销账 `-¥10.00` 松绿、赊账挂账 `+¥` 赭色，含每笔后余额与时间），无线上支付按钮，符合计划边界。

## 指标
- 折叠与展开态 `bodyScrollWidth = docScrollWidth = 375`，最小字号 `12px`，`<12px` 文字 0，最小触控高 44px，pageerror 0。

## P0 / P1 / P2
- P0: None / P1: None / P2: None

## Evidence Reviewed
- `docs/design/qa/mine-u1/m9-mine.png`
- `docs/design/qa/mine-u1/m9b-mine-credit-collapsed.png`
- `docs/design/qa/mine-u1/m9c-mine-credit-expanded.png`

## Required Follow-up
- 无
