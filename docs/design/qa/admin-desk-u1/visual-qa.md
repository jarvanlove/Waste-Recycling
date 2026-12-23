# Visual QA Report: admin-desk-u1（0.24.0 订单看板、历史与称重结算台）

## Verdict
- Release: **Pass**
- Reviewed viewports: 1440×900（桌面）、820px 平板断点（抽屉）、390×844（手机）。
- 环境：隔离临时 PostgreSQL 库 + 真实后端 + `admin/dist` 生产构建产物；所有订单、客户称呼、手机号、抹零金额均为托架经真实 API 下单/结算产生（无写死假数据在组件代码中）。

## Golden 对照（`design-demos/polish-v1/admin.html` 的 a2 / a3 / a4 / a5 / am1 / am2）
| 页面/模块 | 对照结论与精修记录 |
|---|---|
| 桌面订单看板（对照 a2） | 顶栏「订单看板 + 看板视图/历史订单分段 + 日期 + 手机号/单号搜索」、四张概览统计卡、三列状态看板完全对齐。打磨环发现并修复顶栏月份漏 `+1`（原显示 11月23日 → 修正 12月23日，已补 vitest 防回归）。逾期卡红描边+「已逾期 N 天/小时」置列首，手机号 3-4-4 大字+复制+`tel:` 拨号、备注浅黄底块、核销码、「抹零 ¥0.32/¥0.40」与 Golden 一致。 |
| 有意差异（诚实边界） | ① 侧栏不放刀 5 才做的「欠款管理」与「混装一口价」假入口（保留现有「库存」路由名）；② 侧栏底部显示「站长 / 仓笑」而非写死的「王师傅（站长）」——系统无站长姓名数据源，不伪造身份；③ 刀 4 不写「改期将触发微信通知」（订阅通知是刀 5），改期弹窗文案为「确认后立即同步看板与订单详情」。 |
| 改时间弹窗 | 自绘 `ReslotModal`：今天/明天/后天快捷卡 + 其他日期 `type="text" inputmode="numeric"` 输入 + 自绘 listbox（3 档时段，已过期档禁用置灰），废除 `SLOT_CYCLE` 循环跳档。Esc 关闭实测通过。 |
| 历史订单（场景⑧） | 状态 chips + 电话/单号/地址搜索 + 起止日期 + 分页表格；「详情」就地展开明细/地址/核销码；「导出 CSV」经 axios 携带 `X-Admin-Token` blob 下载（实测 `orders-20261223.csv`，1659 字节，UTF-8 BOM，10 行）。手机 390 下切换卡片列表（`a4m-history-390.png`）。 |
| 桌面称重台（对照 a5） | 左栏搜索+大类分组+品类价目；中栏称重卡（大号输入+单位、`-0.5/+0.5` 步进、可改单价、本行金额、「加入明细」）+ 客户信息卡（称呼、电话复制、核销码、地址、备注、关联单号）；右栏本单明细 + 抹零胶囊 chips（抹到整元/¥0.5/¥1，覆盖不叠加）+ 手填优惠 + 议价说明 chips 与输入 + 原价/抹零/实付 `¥ 17.00` + 自绘 radio + 「确认付款」。打磨环把大输入框粗黑底线改为浅底圆角输入盒、chips 改胶囊浅底。 |
| 结算回执 | 「已付款给居民 + 已入账徽记 + 原价 ¥17.56 / 抹零优惠 -¥0.56 / 议价说明原文 / 实付 ¥ 17.00（微信转账）」+「再开一单」（`a5b-desk-paid.png`）。刀 4 不放「赊账挂账」按钮与「打印小票」（属刀 5），不放假功能。 |
| 手机称重（对照计划指定单流 + am2） | 按 0.24.0 计划指定结构：顶部搜索+大类胶囊+常用品横滑+品类网格 → 中部大号输入（步进按钮精修为 44px 高触控热区）+ 本行金额 + 单价 + 加入明细 → 关联客户卡 → 可展开明细抹零抽屉（`a5m-desk-bill-390.png`）→ 底部固定「明细（N）· 实付 ¥X」+「确认付款」。与 am2 差异：明细用抽屉而非平铺、导航用侧栏抽屉（计划 2A 指定方案）。 |

## P0 / P1 / P2
- P0: None / P1: None
- P2（非阻塞，如实登记）：移动端底部未采用 am1/am2 示意中的固定 tabBar，统一走计划确认的「侧栏抽屉」（汉堡+遮罩+Esc 已实测）；如用户试用后更喜欢底部 tabBar 可小刀迭代。

## 关键交互实测
- 复制手机号反馈横幅：True（剪贴板拒绝时降级 execCommand，已单测覆盖）
- 改期 listbox 键盘 ArrowDown 移动 `aria-activedescendant`：True，选项数 3
- 桌面无原生 spinner：True；结算回执文本：`已付款给居民 / 已入账 / 单号 R20261223-0004 / 原价 ¥17.56 / 抹零优惠 -¥0.56 / 议价说明：纸箱淋湿了一点，给客户抹到整元 / 实付 ¥ 17.00（微信转账） / 再开一单`
- 平板抽屉打开 / Esc / 遮罩关闭：True / True / True；手机抽屉 Esc 关闭：True
- 手机明细抽屉可展开：True；桌面与手机 pageerror：[] / []

## Evidence Reviewed
- Approved design sources: `design-demos/polish-v1/admin.html`, `design-demos/polish-v1/shots/final/a2.png`, `a5.png`, `am1.png`, `am2.png`
- Browser screenshots:
  - `docs/design/qa/admin-desk-u1/a2-orders-board.png`
  - `docs/design/qa/admin-desk-u1/a3-reslot-modal.png`
  - `docs/design/qa/admin-desk-u1/a4-history.png`
  - `docs/design/qa/admin-desk-u1/a5-desk.png`
  - `docs/design/qa/admin-desk-u1/a5b-desk-paid.png`
  - `docs/design/qa/admin-desk-u1/a820-drawer-open.png`
  - `docs/design/qa/admin-desk-u1/a2m-orders-390.png`
  - `docs/design/qa/admin-desk-u1/a2m-drawer-390.png`
  - `docs/design/qa/admin-desk-u1/a4m-history-390.png`
  - `docs/design/qa/admin-desk-u1/a5m-desk-top-390.png`
  - `docs/design/qa/admin-desk-u1/a5m-desk-bill-390.png`

## Required Follow-up
- 刀 5 接回「赊账挂账」按钮、「打印 80mm 小票」与欠款入口（属 0.25.0 范围，非本切片缺陷）。
