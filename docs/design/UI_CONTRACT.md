---
title: Product UI Contract
status: draft
updated: 2026-12-23
---

# Product UI Contract

## Design Authority

Visual sources are authoritative in this order:

1. Approved Golden Screens or approved Figma nodes.
2. Product goals, user tasks, real content, and accessibility needs.
3. Project design tokens, product components, and interaction patterns.
4. Approved Design RFCs and decisions.
5. Project UI Skill Registry.
6. Generic or third-party UI Skills, library defaults, and model preferences.

Lower-priority sources must not override higher-priority sources.

## Project Facts

- Design Authority owner: 用户本人（三方向盲选记录见 design-demos/direction-approved.md）
- Approved Figma sources: 无（高保真原型替代：design-demos/dir-1.src.html / dir-1-admin.src.html）
- Approved Stitch directions: 无；已批准方向 = dir-1 留白信任
- Component entrypoint: admin/src/App.vue + admin/src/styles/ui.css + 自绘组件（如 admin/src/components/ReceiptPaper.vue；Element Plus 已于 0.24.0 卸载，禁止原生 select / number / search 外观）
- Token source: admin/src/styles/tokens.css
- Browser verification command: Playwright 截图（docs/design/qa/<task-id>/）
- Screenshot location: docs/design/qa/
- Accessibility verification command: 对比度人工核对 + Playwright 快照
- 库存模块（admin /inventory）无高保真原型（dir-1-admin 五模块不含库存），2026-12-08 用户裁定为有意差异；视觉由 dir-1 留白信任语言 + LedgerView 既有版式块推导（inventory-u1，对照源记录于 qa/inventory/visual-qa.md）
- 设置模块（admin /settings）对照 dir-1-admin 模块五原型，登记三项有意偏差（2026-12-08 用户裁定，settings-u1）：① 品类行与编辑弹窗不含单价字段（定价归价目表模块）② 原型「站长账号」（改密码）改造为站点信息表单（站名/营业时间/地址/电话）③ 操作列含删除按钮（原型无删除，删除仅无引用时可用）
- 小程序我的页/下单页新增电话行（dir-1-mp-pages 原型无站点电话），2026-12-08 登记为有意推导：电话来自 GET /api/site 单例，无电话时不渲染
- 0.11.0（2026-12-08）：流水账卖货弹窗新增「出库品类（可选）」**自绘下拉**（UI 铁律：禁原生 select，button+listbox、键盘可达）+ 按计价方式出 称重/数量 输入（挂品类 = 卖货同时记出库流水，超结余 422 服务端文案上屏，挂品类时按钮明示「入账并出库」）；库存页「最近入库」段更名「最近流水」并加 出库/入库 文字方向标、聚合改净结余口径，品类表时间列保留「最近入库」语义。两页均无原型基线或原型无该入口，属 dir-1 语言推导（ledger-u1 / inventory-u1，截图与 QA 报告已更新）
- 0.11.0 审查修复轮（2026-12-08，codex ×3 判定 CONTESTED → 全项修复）：结算台新增「结果未明锁单」交互态（异常分支，证据为 vitest 用例）；下拉 Enter 按聚焦项选中；幂等键 getRandomValues 兜底（LAN HTTP 非安全上下文）。驳回登记（留后续切片）：计价方式变更存量守卫、卖货幂等键、flow.sale_id 对账外键
- 0.13.0（2026-12-09）：小程序登录页（mp-login-u1）为 U1 新页，品牌名+Slogan+单按钮，视觉零新增 hex，按钮复用墨绿实底语言；管理端设置页「问一问引擎」区块（settings-llm-u1）复用 settings-u1 区块语言，radio/switch 全自绘（UI 铁律），供应商未配置时 disabled + 提示
- 0.18.0（2026-12-11）：管理端经营完善（ledger-u1 / inventory-u1 / admin-desk-u1）：① 流水账汇总卡与表格间新增筛选栏（快捷区间分段 + `YYYY-MM-DD` 纯文本起止输入 + 收支分段）与分页脚，头部新增「导出 CSV」（axios blob 下载，规避 X-Admin-Token 无法走原生链接的问题），原型无此入口属有意推导；② 库存「最近流水」升级「出入库流水」，新增品类自绘 listbox + 方向分段 + 分页脚（无原型基线，沿用 dir-1 推导）；③ 称重台新增品类搜索框、品类行改语义化 `<button>`、选品/入行自动聚焦称重框、Enter 入行、点击明细行回填修正。零新增 hex、零新依赖；390px 下固定侧栏挤压属既有桌面站长端外壳限制。实拍脚本 `qa/shot_admin_ops.py`，证据见各模块 `qa/*/{visual-qa.md,accessibility.md}`
- 2026-12-23 **Approved Golden（用户已正式批准）**：3A 留白信任精修终稿（第 5 轮）`design-demos/polish-v1/`（小程序 10 屏 375×812 `mp.html` + `shots/final/m1..m10.png`、管理端桌面 12 屏 1440×900 与手机 3 屏 390×844 `admin.html` + `shots/final/a*.png` / `am*.png`、总览 `index.html`、对比 `compare.html`）。用户批准原话：「设计稿通过，开始刀 3」（完整登记见 `design-demos/direction-approved.md`），对应 Design RFC `docs/design/decisions/2026-12-23-polish-v1-design-rfc.md`（状态 Approved）与 `brand-spec.md`。baseline 保持 `dir-1 留白信任` 与 `UI_VISUAL_BASELINE.json` 不变（3A 深度精修，非另起方向）；自刀 3（0.23.0）起小程序视觉实现以 `mp.html` / `m*.png` 为 Approved Golden，管理端刀 4/刀 5 以 `admin.html` / `a*.png` / `am*.png` 为 Approved Golden，对应 `ui-tasks/*.yaml` 对照路径已同步。
- 2026-12-23（0.26.0 UX 全量修复）：按用户「全量修」裁定，在保留批准 Golden（`design-demos/polish-v1/`）与 `dir-1-liubai-trust` baseline 不变前提下做密度、遮挡与交互纠错：小程序首页 6 胶囊单行不贴边且首屏完整露出送站按钮；卖废品「全部」按大类分组标题、勾选计数含待填项、错误收敛为底栏上方单一可关闭内联条（去除顶部大红卡与 toast 叠加）；订单详情底部 safe-area 留白避让 Home 横条、结算 hero 合并单行、取消态提供「再卖一单」；我的 0 欠款不再显示绿色 ¥0.00 角标；问一问输入栏加 safe-area 底垫。管理端价目吸底保存条改为仅有修改时出现避免首屏遮「旧空调」、调价记录涨跌筛选与分页；设置页站点信息上移并加分区锚点、系统内置「混装暂存」标识无删除、删除按钮红框/中性灰禁用分明、去 `ElMessage` 改内联状态条、去「119 元 token 套餐」字样；称重台优惠输入两位小数过滤与失焦格式化、抹零金额与议价说明分组、零优惠不占行、混装空输入无 ¥0.00 假明细与 3 步引导卡、禁用主按钮实色对比 ≥4.5:1；新增 `admin-orders-u1`（`OrdersView.vue` 此前无独立 U1 yaml）登记固定标题/tab 不跳位、完整订单号、日期掩码与改期单数据源；库存/流水/设置统一 Golden 圆角卡片风格，流水汇总分组与全宽图表/空态、筛选分段框不断裂，欠款 0 客户引导卡与禁用导出。
- 2026-12-23（0.25.0 刀 5）：欠款管理页（`CreditsView.vue` / `admin-credits-u1`）对齐 Golden `a7.png`；称重台混装一口价模式对齐 `a5m.png`、小票预览与 80mm 打印对齐 `a9.png`；库存混装批次与右侧拆包抽屉（`inventory-u1`）对齐 `a8.png`；流水账赊账/还款 5 格口径与筛选（`ledger-u1`）对齐 `a10.png`；小程序「我的欠款」卡（`mine-u1`）与订单详情「微信进度提醒 / 开启提醒」及赊账完成态（`mp-order-flow-u1`）延续 `m9.png`/`m7.png`/`m8.png` 纸感 token。全部保留 `dir-1-liubai-trust` baseline 与零新 hex 约束，6 个 U1 均经 `otw.ps1 ui record-evidence → check --phase close (passed=True) → set-stage closed` 关闭。

## Visual Direction Baseline

- Project baseline: `docs/design/UI_VISUAL_BASELINE.json`
- Shared direction registry: `<runtime-root>/00_system/registry/ui_visual_directions.json`
- Direction selection: dir-1 留白信任（见 UI_VISUAL_BASELINE.json）

When no approved screen, Figma node, or existing project baseline exists, use the registry fallback direction. Do not randomize colors. The registry contains six production-safe defaults, controlled directions that require an explicit user choice, and reference-only palettes that cannot become a production baseline.

The first approved U1+ direction becomes the project baseline. U1 and U2 work must retain it. A different direction requires a U3 task, an approved Design RFC, and an updated project baseline. Implement semantic tokens such as canvas, surface, text, border, action, accent, and focus state; do not add ad hoc hex values from a color chart.

## Implementation Boundaries

- Reuse approved project components and tokens before adding a new visual value.
- **UI 铁律（2026-12-08 用户裁定）：管理端所有组件自绘，禁止浏览器原生控件外观**——原生 `<select>` 的系统展开层无论怎么加样式都算违规；radio/checkbox 须隐藏 input + 自绘圆点且键盘可达（SettingsView/LedgerView 先例）；下拉用自绘 listbox（LedgerView 卖货弹窗先例）。样式零新增 hex，键盘可达（focus-visible、方向键/Esc）。
- Do not change information architecture or visual direction during implementation.
- Do not install a UI library, icon set, font, or visual baseline without an approved Design RFC.
- Do not update a Golden Screen or screenshot baseline without explicit approval.
- Do not use a controlled visual direction without recording the user's selection note on the UI task.
- A named third-party UI Skill may propose or execute only the role recorded in `UI_SKILL_REGISTRY.yaml`.

## Required States

When relevant, cover default, hover, active, focus-visible, disabled, loading, empty, error, success, permission, long-content, and responsive states.

## Evidence

Material UI work needs fixed-viewport browser screenshots, a Visual QA report, accessibility evidence, and explicit Design Authority approval before release.
