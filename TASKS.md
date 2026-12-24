# Tasks

## Now

- 0.28.3 称重台桌面撑满首屏高度已完成收口（见下方 Done）。下一步：用户浏览器 Ctrl+F5 验收称重结算台底部贴合屏幕、无下方灰底空白带。

## 0.21.0 收口记录

- 0.21.0 数据止血与品牌统一：verify/pytest 一次性临时库隔离；物理备份后经 dry-run 用户确认清洗开发库（订单 293→1、结算 190→0、卖货 122→4、流水 207→0、用户 12→1）；品牌统一「仓笑」。第十八轮三镜 REJECT 的 9 项去重问题全部修复：发布后首次打开/复核失败立即经统一 `Move-BackupToQuarantine` 隔离坏档不占 `Keep` 配额且不删旧档（新场景 `post-publish-pre-open-corrupt` Keep=2 跨轮验证 A+C）；`stop_owned_psql` 用 `GetProcessById` 持有句柄核 `StartTime` Ticks 后 `$proc.Kill()`（实战拦截 PID 20752 被 WeChatAppEx 复用误杀），`tasklist` 核 `psql.exe` 映像名；未确认进程树/本人 psql 未杀净登记 `_drop_forbidden_reasons` 拒绝 FORCE DROP；建库后立即注册 atexit、正常结束（含单场景）显式验证删库成功后才退出 0；修复 `observer-endpoint.py` NameError 并实跑通过；非取消白名单场景 `script_leftovers` 非空在测试兜底前直接判失败；篡改注入只捕 `WriteAllBytes` 的 `IOException` 并核旧档 `previous_hash` 与新增路径归属；预检与 `stop_pid` 统一 `timeout --kill-after=2s 10s` 并严核 `ps -W -p` 行；并发脚本删除宽泛 `pg_cancel_backend` 改被动等待后端退出。全量 pytest 244 passed，`bash -a` 与普通完整 verify 两轮 `full-baseline=matched` PASSED，双 PowerShell 17 场景 × 2 = 34 组故障 + 三项变异自检 + 双宿主 `-WhatIf` 单次 RC=0，安全/边界单测、observer 端点、并发、JUnit 28 项、admin build、真实备份 `round18-final`（43,315B，`pg_restore --list` 143 行）全过，开发库业务数据不变、`temp_dbs=0`；第十九轮三镜 REJECT 的 9 项去重问题亦已全部修复（`.quarantine-pending` 持久标记跨轮防挤旧档、psql `OpenProcess` 内核句柄 + `GetProcessTimes` 同源 Ticks + `psql:` 默认禁删白名单回执、`run_injected` Job Object + 启动闸 + `run:` 默认禁删统一全部备份子进程、pytest 去裸 PID taskkill、`instance_key` 创建实例冻结绑定与临界区 `_require_no_other_backends`、`stop_pid` `WINPID` 表头校验与计数哨兵变异对照、第 18 场景跨轮真实独占锁与第 4 项变异；并根除 `pre-freeze-corrupt` 中点假绿、`re.sub` 未锚定、基线缺失假绿三处测试缺陷），实测 pytest 244 passed、两轮 verify `full-baseline=matched`、36 组故障+四项变异+双宿主 WhatIf RC=0、vitest 79、admin build、`round19-final` 备份全过、临时库零残留；第二十轮复审按用户决定不再追跑（第十九轮修复尚未经 Codex 复审确认无 high/medium，剩余风险已记录于 `.reviews/0.21.0-round19/lead-judgment.md`）。

## Next

- 用本机微信开发者工具 `C:\Work\application\微信web开发者工具\cli.bat` 自动做一轮小程序原生编译与平台兼容冒烟（canvas 2d 结算单导出、tabBar PNG、scroll-view/input、WXSS），修好问题后向用户交付「导入步骤 + `.env` 准备项 + 重点业务验收动线」一次测透材料。
- 用户侧待办（代码外事务）：微信公众平台申请订阅消息模板（含 `thing1`/`character_string2`/`thing3` 关键词）并在 `.env` 填入三个模板 ID；如需在真实手机上测试，正式域名备案与 HTTPS 配置。

## Blocked

- （无）高保真设计稿已于 2026-12-23 获用户批准（「设计稿通过，开始刀 3」），刀 3 已完成，刀 4/刀 5 按批准稿推进。

## Done

- 2026-12-24: 0.28.3 称重台桌面撑满首屏高度（针对用户 1915×935 实拍即约 90% 浏览器缩放、CSS 视口约 2128×1039 时卡片下方留出约 200 CSS px 灰底空白的问题：`.desk-workspace` 改 `align-items: stretch` 与 `min-height: calc(100vh - 84px)`，`.cat-list-wrap` 与左侧品类组按比例分配高度且分组标题行 `auto`、按钮行 `minmax(50px, 1fr)`，`.weigh-col` 的 `.big-input-box` 弹性增高，结算面板拆 5 个功能块 `space-between` 分布；在 1920×1080、1440×900、2128×1039 三视口实测左右底边统一贴到 `vh - 16`、`docH <= vh` 无纵向溢出、结算面板最大块间距 ≤44px、开发库 12 表零变化，390 手机布局未变；vitest 138 passed、vite build 通过）
- 2026-12-24: 0.28.2 称重台桌面两区布局重做（按用户反馈推翻 0.28.1 三栏等高内嵌滚动方案：去掉 `.desk-container` 1440px 居中与两侧大灰边、去掉 `.cat-list-wrap`/`.bill-list-wrap` 内嵌滚动与底部裁切、去掉右卡中间空白洞；改为左 360px 品类通栏两列 53px 按钮完整平铺（奇数尾项通栏），右侧 `.desk-side-top` 称重与客户卡并排且 `.walkin-body` 居中、下方 `.bill-card > .bill-main-grid` 明细列表与 360px 浅底结算面板左右分栏，`.total-break` 去掉 `margin-top: auto`；1440 与 1920 视口左右主体底边差约 3px、确认付款首屏可见、手机 390 未变；vitest 17 文件 138 passed、vite build 与产物密钥检查通过、Playwright 几何断言全过且开发库 12 表零变化）
- 2026-12-24: 0.28.1 称重台桌面三栏对称与小程序图标尺寸修复（称重台 `.desk-container` 居中 max-width 1440px 与顶栏边缘对齐、列宽 248/弹性/420、`.cols` 等高且限首屏高度、`.cat-list-wrap` 与 `.bill-list-wrap` 卡内滚动、收款区成组固定底部且确认付款 1440×900 首屏可见；`app.wxss` 全局补 `.ic-xs` 26rpx 与 `.ic-sm` 28rpx 宽高修复 `sell` 顶部胶囊 248px 大白框与 `order-detail` 图标撑破；mp-harness 模拟微信原生 `<image>` 320×240 默认尺寸；新增 `test-image-size-rules.mjs` 校验 36 个 `<image>` 宽高与 vitest 工作台结构断言；vitest 17 文件 138 passed、vite build 通过、pytest 278 passed、mjs 22/22 且 config.js SHA-256 未变；Playwright 实测 1920×1080 与 1440×900 左右卡底边差 0px、确认付款按钮首屏内、小程序 `.mode-seg` 高 52px 图标 14×14 无溢出、开发库 12 表零变化且 MP 临时库已 drop）
- 2026-12-24: 0.28.0 双端 UI 降噪与去术语化（管理端 7 业务页删同名 `.d-title`/副标、左栏删 `.d-user` 身份块、手机统一外壳 `.mob-bar` 标题；流水 8 KPI 卡合并为 4 格 `.sum-strip` 数字条首屏完整露出 9 行、去公式行/分组标签/大空态框、空态不画图例；「导出表格」中文文案、历史订单与改期接自绘 `DatePicker` 中文 placeholder 与中文报错、引擎配置「密钥状态/AI 密钥/AI」与型号 chips 自绘折叠区、后端引擎报错中文话术；小程序首页压缩为营业时间状态行与「小助手帮您估价查单」、卖品删 `.mode-hint`、`statusMeta`/`methodLabel` 中文兜底；`UI_CONTRACT.md` 立 4 条硬规则；vitest 17 文件 137 passed（含模板禁词扫描）、vite build 通过、pytest 278 passed、小程序 mjs 21/21（含新增 UI 文案规则脚本）；管理端实拍 1440/390 与小程序隔离临时库 375 截图逐张核对无重复标题无溢出且开发库 12 张业务表行数零变化）
- 2026-12-24: 0.26.1-ux-fixes 小程序上门收/送到站区分与返回改选、我的地址表单内缩与双等分按钮、管理端设置真 Tab（含键盘方向键与 ARIA）、流水自绘 DatePicker 月历弹层与手输掩码、称重台按 Golden a5 紧凑重排与摘要提顶栏、欠款横向 KPI 与单张通栏空态卡/搜索表头对齐；pytest 272 passed、vitest 16 文件 129 passed（含 DatePicker 点选用例与设置真 Tab 断言）、小程序 19/19 脚本（新增导航标题/上一步/第2步切换断言）、vite build 与产物密钥检查全过；Playwright 连真实 5173 逐页截图+交互实测（开发库 12 张业务表行数前后零变化、无 <12px 文字、禁用钮 opacity 全 1）+ mp-harness 隔离临时库 10 组状态截图实测无溢出，证据在 `docs/design/qa/0.26.1-fixes/`
- 2026-12-23: 0.26.0-ux-fixes 双端 UX 全量修复与开发库假数据清理（开发库先物理备份 `waste_recycling_2cf0e22937a70594_20261223_172307.dump` 后单事务清除 4 笔测试卖货 ¥7,400、20 条测试调价记录与测试订单 4818 及明细，保留真实用户；后端品类接口下发 `is_system` 区分系统内置品类；小程序修首页价目/底部留白/空地址括号/卖品步进与时段校验/订单详情与列表排版等 5 项硬伤+7 项排版细节；管理端修订单 H1 固定与看板/历史分段 tab、完整单号点击复制、日期输入掩码、取消按钮危险描边、改期弹窗日期单源、库存统一卡片与混装批次去套娃、流水今日/本月分组与赊账口径注及 HTML 横轴图表、欠款空态导出禁用与右卡留白、价目修改行单侧竖条、设置开关对比度与 LLM 区、称重台抹零、手机窄屏孤字折行与溢出；pytest 272 passed、vitest 16 文件 128 passed、小程序 19/19 脚本、vite build 与产物敏感串检查全过；隔离临时库实拍 23 组管理端+18 组小程序指标全绿且开发库 9 张业务表行数零变化；12 个 U1 `ui check --phase close` 全过并 closed）
- 2026-12-23: 0.25.0 赊账欠款、混装一口价收购与拆包、80mm 小票打印与微信订阅通知闭环（新增欠款管理页与侧栏角标、称重台赊账与混装一口价模式、库存批次进度与拆包抽屉及尾差损耗完结、台账 `repay` 还款销账与现金净结余口径、ReceiptPaper 与 80mm `@media print`、小程序「我的欠款」卡与订单详情「开启提醒」订阅上报；迁移 `c9e1f2a3b4c5`；pytest 271、vitest 16 文件 111、18 个 mjs + check-structure、隔离 verify 含 `25-credits-mixed-notify.sh` 全过；双托架实拍 1440/390/375 经两轮视觉打磨修复 390 欠款输入框溢出/11px 徽标/小票负零抹零/按钮对比度等，6 个 U1 `ui check --phase close` 全过并 closed；按用户铁令未运行任何 review 动作）- 2026-12-23: 0.24.0 管理端按批准 polish-v1 Golden 落地密码登录与核心作业（登录页/守卫/退出二次确认、移除 VITE_ADMIN_TOKEN 与卸载 element-plus、≤960px 侧栏抽屉、看板逾期置顶/电话复制拨打/历史筛选详情与鉴权 CSV 导出/自绘改期 listbox 废除 SLOT_CYCLE、称重台抹零议价说明与「确认付款」回执及手机专用单流+明细抽屉、今日价目行内批量即改吸底保存栏无发布按钮、设置按钮/单位 listbox/LLM 同高按钮与提示精准改；后端补 BoardOrderOut 结算字段与 export.csv；新增长期托架 qa/admin-harness；vitest 103、pytest 261、18 个 mjs、build、隔离 verify 全过；两轮截图打磨修复 --r-pill/月份 getMonth/吸底保存/44px 按钮/ledger 溢出等；5 个 U1 `ui check --phase close` 全过并 closed；按用户铁令未运行任何 review 动作）
- 2026-12-23: 0.23.0 小程序按批准 polish-v1 Golden 落地 UI 与交互（7 页面四件套重写、原生 tabBar PNG、两步下单与结构化日期时段/手机号强校验/粘贴拆地址/常驻三处错误提示、问一问 order_card 查单卡与域外快捷按钮、订单状态筛选与取消单展示、详情 6 格核销码/真实时间轴/抹零明细/电子结算单 canvas 保存相册、我的资料与地址分字段读写及退出登录、登录页真实错误常驻卡；Agent 增 `out_of_domain`；新增长期托架 `qa/mp-harness/`；pytest 259 passed、22 个 mjs + check-structure、vitest 79、admin build、隔离 verify 全过，5 个 U1 `ui check --phase close` 全部 passed=True；按用户铁令未执行任何 review/Codex 复审）
- 2026-12-23: 0.22.0 后端数据模型与核心接口地基 + 管理端密码登录 API（迁移 `b7c2d8e4f901`、双通道 `require_admin`、上门强制手机号与真实时段、6 位核销码、状态时间戳、历史查询分页、抹零与赊账 debit 挂账、品类单位、地址拆分与用户资料；pytest 258 passed、连续两轮隔离 verify PASSED）
- 2026-11-26: Initialized project-level AI control files.
- 2026-12-02 → 2026-12-08: V1 实现冲刺——价目 0.2.0 / 订单 0.3.0 / 看板结算 0.4.0 / 流水 0.5.0 / 我的地址 0.6.0 / 问一问 0.7.0 / 库存 0.8.0 / 设置 0.9.0（每切片含对抗审查修复轮）
- 2026-12-08: V1 收尾 0.9.1-ops——DEPLOYMENT/OPERATIONS/TESTING 写实、PRODUCT_SPEC 填实、wiki file-back
- 2026-12-11: 0.18.0 管理端经营完善——台账筛选/分页/CSV 导出 + 库存流水筛选/分页 + 称重台搜索/回车入行/明细回填 + 汇总下推 SQL（U1，codex ×3 修复轮 12 落地 / 4 驳回）
- 2026-12-11: 0.19.0 工程化三项——`scripts/review.sh` codex 三镜审查脚本化（敏感文件排除/超时/串并行）+ `verify-orders.sh` 模块化（统一 EXIT cleanup）+ `scripts/db/backup-postgres.ps1` 原子备份与任务计划程序模板
- 2026-12-14: 0.20.0 数据库索引性能——7 个热查询复合索引（手写迁移 `e6f7a8b9c0d1`）+ 隔离临时库 PG16 `EXPLAIN (ANALYZE, BUFFERS)` 前后基准 + 索引计划回归测试（5 例）

## When To Update This File

Update this file when:

- A task starts, changes scope, becomes blocked, or is completed.
- Verification leaves residual risk or follow-up work.
- User feedback becomes a bug, requirement, documentation task, or release task.

Keep task rows concise. Put detailed analysis in `docs/ai-workflows/`, an ADR, or the project wiki when it has long-term value.
