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

- 2026-12-24（0.27.0，用户给定 4 条 UI 原则，长期适用于双端迭代）原话：「减少多余的辅助文字，把注意力放回布局和交互设计上。减少重复说明，按钮和功能已经表达清楚的内容，不必反复解释。让布局承担信息传达，通过图标、层级和交互引导用户。把界面空间留给核心功能，提升整体视觉和使用体验。」并指出「很多页面存在不必要的元素」。据此清理双端重复副标、KPI 副说明、混装步骤说明卡、卖品步进提示与重复模式句、我的页脚重复口径句；Golden 与 baseline 不变，仅收紧文字密度与补齐交互本体。
- 2026-12-24（0.27.0 新交互本体登记）：① 称重台 `DupBar.vue`（同品类再次加入内联三选一：累加/覆盖/取消，键盘可达自绘按钮）与 `VoidPanel.vue`（红冲原因快捷 chip + 输入 + 确认，内嵌称重台回执与订单页 `u-overlay`/`u-modal` 弹窗）沿用 dir-1 纸感 token 与松绿主色，不新增 hex；② 设置页新增第 4 个真实 Tab「账号安全」（`tab-acct` / `sec-acct`），补回 dir-1-admin 原型本有的站长改密区（此前登记为有意偏差②，现恢复该能力但布局仍保持单面板 Tab 形态），密码输入框复用 `.site-input` 视觉但独立 `.pwd-input` 类；③ 欠款页客户名旁账龄徽标（30/60 天分色）、标题右侧按余额/按天数分段、手机号行复制账单按钮均用既有 token；④ 小程序卖品实物参考卡整行可点（≥88rpx 热区）+ 自绘 switch 免估重开关（≥96rpx 行高），未估重金额态显示「按实称为准」而非 ¥0.00。

- 2026-12-24（0.28.0 双端 UI 降噪与去术语化）：在保留批准 Golden 与 `dir-1-liubai-trust` baseline 的前提下，删管理端 7 个业务页同名 `.d-title` 与重复副标、删左栏底部不可点 `.d-user` 身份块（手机由外壳 `.mob-bar` 唯一承担标题）；流水账 8 张 KPI 卡合并为 4 格紧凑 `.sum-strip`（次级赊账/今日/还款口径作小注，首屏完整露出 9 行流水）并去筛选分组标签与公式行；历史订单与改期自定义日期全面接入自绘 `DatePicker`；导出/日期/引擎配置/状态回退全部中文化，型号 chips 收进「可选型号参考（点一下填入）」自绘折叠区；小程序首页大字品牌块收为「营业中 · 时段」状态行、删底部重复说明，卖品删 `.mode-hint` 复读行保留方式胶囊与原生导航标题；立 4 条硬规则并配模板正则 vitest 与小程序 wxml/statusMeta mjs 防复发测试。证据：`docs/design/qa/0.28.0-denoise/`。

## Visual Direction Baseline

- Project baseline: `docs/design/UI_VISUAL_BASELINE.json`
- Shared direction registry: `<runtime-root>/00_system/registry/ui_visual_directions.json`
- Direction selection: dir-1 留白信任（见 UI_VISUAL_BASELINE.json）

When no approved screen, Figma node, or existing project baseline exists, use the registry fallback direction. Do not randomize colors. The registry contains six production-safe defaults, controlled directions that require an explicit user choice, and reference-only palettes that cannot become a production baseline.

The first approved U1+ direction becomes the project baseline. U1 and U2 work must retain it. A different direction requires a U3 task, an approved Design RFC, and an updated project baseline. Implement semantic tokens such as canvas, surface, text, border, action, accent, and focus state; do not add ad hoc hex values from a color chart.

## Implementation Boundaries

- **位置唯一律（0.28.0 起）**：菜单（桌面左栏高亮项、手机外壳顶栏当前菜单名、小程序原生导航标题与 tabBar）已经表达当前位置时，页内左上角不得再重复同名大标题（`.d-title` / `<h1>`）或同名副标；页内只保留功能切换 Tab/分段、窄工具条（状态徽标 + 操作按钮）或真实业务汇总数字。
- **零技术术语律（0.28.0 起）**：面向站长与居民的可见文字（按钮、标签、placeholder、报错、提示、空态）必须是自然中文业务话术；除通用计量单位（如 `kg`）和模型供应商专名（`MiniMax`/`DeepSeek`）外，禁止出现 `YYYY-MM-DD`、`CSV`、`UTF-8`、`LLM`、`API key` 及后端裸英文状态码回退（未知状态统一中文兜底如「处理中」）。导出按钮统一叫「导出表格」或「导出欠款表」，日期用自绘 `DatePicker` 配中文 placeholder。
- **副标题与小注准入测试（0.28.0 起）**：每条副标题、说明小注、公式行必须通过「删掉它，用户还能不能正确操作？」测试——不能通过即删；必要的口径公式放进数字条/指标的悬停 `title` 或帮助提示，不占正文常驻行。
- **增量合并优先律（0.28.0 起）**：新功能优先合并进既有工具条、分段或卡片内，禁止默认往页首/页尾追加新卡片、新说明条或新 KPI 组；多张同口径指标卡优先合并为一条紧凑数字条（赊账、还款等次级口径用小标签顺带体现）。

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
- 2026-12-24（0.26.1 深度布局与交互修正，用户原话直接裁定）：在批准 Golden 与 `dir-1-liubai-trust` baseline 不变前提下修正实现偏差并响应用户新指令：① 小程序卖废品入口区分——`mode=door/station` 分别设置原生导航标题「上门收 / 送到站」与首屏说明、底栏按钮文案（「下一步：预约上门 › / 下一步：到站信息 ›」），第 2 步导航标题为「确认上门预约 / 确认送到站」，顶部提供「‹ 上一步改选品（保留勾选）」与就地方式切换；送到站第 2 步拆为站点信息卡与联系/备注卡，空地址给醒目提示不静默；选中态图标改白秤 `scaleWhite` 不再误用导航箭头；步进器改紧凑 64rpx（`::after` 扩热区）、禁用时段改实色浅底。② 我的地址新增/编辑表单内缩 28rpx 与卡片标题对齐（修掉卡片左右 padding 为 0 导致表单通栏贴边外凸）、加「新增地址 / 编辑地址」标题、联系人/手机号等宽对齐、取消/保存改等宽撑满双按钮（对齐拨打/导航双按钮语言）。③ 管理端设置页顶部分区锚点胶囊改为**真实 Tab 选项卡**（`role="tablist"` / `role="tab"` / `role="tabpanel"`，仅激活面板可见，支持 ArrowLeft/ArrowRight 循环切换；这是用户 2026-12-24 明确要求覆盖 Golden a11 三区块平铺的裁定），站点信息采用首行双列、地址与电话跨行通栏且输入框右边缘对齐。④ 流水账自定义日期改自绘 `DatePicker.vue`（`YYYY-MM-DD` 手输 + 8 位数字掩码 + 日历图标弹出月历点选 + 上下月切换 + 今天/清空 + Esc/外点关闭，禁原生 `type=date`），右上角移除挤压的日期文本。⑤ 称重台桌面中栏按 Golden a5 紧凑重排（品名+计价徽标左/今日单价右、提示行与大号输入框同框、-1/-0.5/+0.5/+1 步进与手改单价同行、本行金额与「加入明细」左右同行），今日已结摘要提至顶栏副标，移除桌面品类卡右下重复摘要。⑥ 欠款管理 KPI 改左标签右大数的横向紧凑条、0 欠款客户合并为单张通栏空态引导卡（消除左右两张重复且高度不齐的空卡）、搜索框收为 240px 与标题同行并补列表表头，禁用导出改浅灰白实底。证据：`docs/design/qa/0.26.1-fixes/`。
