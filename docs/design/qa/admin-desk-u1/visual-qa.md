# Visual QA Report: admin-desk-u1（0.25.0 增量：赊账挂账、混装一口价与 80mm 小票）

## Verdict
- Release: **Pass**
- 保留刀 4 已验收的品类称重与手机称重主骨架（`a5-desk.png`、`a5b-desk-paid.png`），本刀新增「赊账挂账」支付方式、「按品类称重 / 混装一口价」模式开关、混装一口价录入与入账、80mm 小票预览与 `@media print` 打印版式。
- 环境同刀 5 隔离托架（1440×900 与 390×844），0 pageerror。

## Golden 对照
| 对照 Golden | 0.25.0 实现要点 | 结论 |
|---|---|---|
| Golden a5（称重台） | 顶栏右侧浅底胶囊模式分段开关（白色激活块），「赊账挂账」第三项 radio 与微信/现金并列；挂账回执「已挂账（赊账未付）」+ 赭色「欠款」徽标 | 一致 |
| Golden a5m（混装一口价） | 两张大数字输入卡（总重 kg / 一口价元）+ 参考均价条（明示「仅展示，不反算乘法」）+ 右侧本单明细抹零、客户信息与付款卡 | 一致 |
| Golden a9（小票） | 回执下方 304px 热敏小票预览（仓笑店名、地址电话、单号、日期、明细、原价、抹零、实付/赊账应付大字、欠款提示）+「打印 80mm 小票」按钮 | 一致 |

## 实测业务与打印证据
- 赊账校验：未填 11 位手机号拦截；填写 `13755556666` 后挂账成功，回执标题 `已挂账（赊账未付）`，小票含「本次赊账未付 ¥7.20，已记入客户欠款，请线下核对结清」。
- 混装精确金额：`33.33 kg / 一口价 66.66 / 抹到整元 0.66` 实付 `66.00`（OrderItem.amount 存精确原价，无乘法舍入误差）；回执 `实付 ¥ 66.00（微信转账）`。
- 打印：`printButtonInvokesWindowPrint = True`；`emulate_media("print")` 下打印区宽 `272px`（=72mm），侧栏 `display=none`，`a9-print-80mm.png` 为打印态小票本体实拍。
- 移动端：`resetOrder` 自动复位结算方式避免下一单误挂账；手机明细抽屉内补散客称呼/手机号输入使手机赊账闭环可走通；已挂账后底栏显示「已挂账 ¥X」。

## P0 / P1 / P2
- P0: None / P1: None / P2: None

## Evidence Reviewed
- `docs/design/qa/admin-desk-u1/a5-desk.png`
- `docs/design/qa/admin-desk-u1/a5b-desk-paid.png`
- `docs/design/qa/admin-desk-u1/a5c-desk-credit-1440.png`
- `docs/design/qa/admin-desk-u1/a5m-mixed-desk-1440.png`
- `docs/design/qa/admin-desk-u1/a5m2-mixed-receipt-1440.png`
- `docs/design/qa/admin-desk-u1/a9-desk-credit-receipt-1440.png`
- `docs/design/qa/admin-desk-u1/a9-print-80mm.png`
- `docs/design/qa/admin-desk-u1/a5m-mixed-desk-390.png`
- `docs/design/qa/admin-desk-u1/a5m-bill-credit-390.png`
- `docs/design/qa/admin-desk-u1/a9m-credit-receipt-390.png`

## Required Follow-up
- 无
