# 青山回收 · 站长端（dir-1-admin.html）打磨记录

方向一「留白信任」的管理端全模块延展：订单看板 / 称重结算台 / 价目表 / 流水账 / 设置，一个 1440 宽 browser_window 装下，左侧细线导航切换。

## 交付物

- `design-demos/dir-1-admin.html` — 单文件管理端（inline React+Babel，BrowserWindow 外壳）
- 截图证据：`design-demos/polish/dir-1-admin/`（round-1、round-2 为 polish.py 整页截图；admin-*.png 为 Playwright 各模块走查截图）
- 逐轮日志：`design-demos/polish-log.md` 的 dir-1-admin 段

## 设计语言（与 dir-1.html 完全一致）

- 纸白 #FAFAF7 / 板面 #F4F4F1 / 墨黑 #1A1A18 / 松绿 #2F5D3A（只给价格、主按钮、选中态、收入）
- Noto Sans SC 300/400 标题正文；Noto Serif SC 只给价格与金额数字
- 1px 细线分隔、零圆角、无渐变、无彩色卡片；弹层为细线框 + 纸白底

## 数据口径（示例数据，界面已标注）

- 看板已完成 3 单 = 流水账今日收货付款 3 笔 = 结算台今日摘要初始值（3 单 · ¥261.00），三处数字互相对得上
- 昨日价为假设占位，涨跌 4 涨 2 跌 7 平；本月净额 ¥2,837.40 为示例
- 价目与 spec.md 一字不差

## 打磨轮次

### 第 1 轮（polish.py shot + design_lint + Playwright 走查）

最伤的三处：
1. 窗口内容高 900 不够，看板第三张待接单卡片卡在窗口下边缘 → 内容高 900→1000
2. design_lint 红灯：BrowserWindow URL 栏 13px 低于正文下限 → 13→14
3. 长模块滚动时左侧导航被一起滚走 → 应用壳改侧栏固定、主区自滚（app height 100% + overflow hidden，main overflow auto）

### 第 2 轮（polish.py shot 复查）

- 无新增伤处，定稿。脚本提示「连续 2 屏只有文字和框」为误报：两屏主体是 browser_window 里的管理端高保真界面，检测器不把设备 UI 计为图形；方向一的语言就是细线+留白，不为此加装饰。

## 验证终态

- design_lint：0 红；黄灯仅「A · B · C」中点 12 处（均为方向名、「今日价 · 11月25日」等 brief 指定用法，与 dir-1.html 同款）
- Playwright 全链路点击（共享浏览器，与 mp-pages 协调后完成）：
  - 导航 5 模块切换，状态保持（display 切换不卸载）
  - 看板：接单（待接单→已接单）、完成（→已完成，概览已付 ¥261→¥279 联动）、改时间（时段循环）、取消（撤单）
  - 结算台：选品类→输 15.5kg→加入明细→选旧空调 1 台→加入明细→确认收款→已入账 QS20261125-004 ¥168.60，今日摘要 3 单→4 单
  - 价目表：调价弹层改黄板纸 1.20→1.30，表格今日价/昨日价/涨跌（▲+0.10）即时更新，调价记录追加；发布按钮→已发布态
  - 设置：添加品类（不锈钢 ¥3.50/kg → 金属组，价目表/结算台同源联动）、修改密码弹层确认
- 控制台 0 报错（仅 favicon 404 环境噪音与 Babel 开发提示）
- 三条技术红线：样式对象唯一命名（browserWindowStyles/sharedStyles/ordersStyles/deskStyles/priceStyles/ledgerStyles/settingsStyles/shellStyles/boardStyles）、跨 script 用 Object.assign(window,…)、无 scrollIntoView

## 已知边界（诚实声明）

- 昨日价、本月净额、本周收支为假设占位（spec.md 未给），界面已标「示例数据」
- 模块间仅价目（book）为共享状态；看板完成单不写入流水账、结算台收款不追加流水——原型按模块独立演示，未做全局账本

## 精修轮（2026-11-26 · 按 refinement-brief.md 从"干净"到"精致"）

全部 CSS 手写 transition，零帧动画、零动效库；配色骨架未动。截图走查 round-3~6（round-3 为语法错误无效轮，round-6 为源码重建验证轮），Playwright 独立实例复测。

### 必做项落地

1. **微交互**：金额数字变化 180ms 缩放回弹（SerifAmt 组件，替代数字滚动）；nav/品类/单选 150ms 色过渡；全按钮按压态——松绿 :active brightness(0.92)（加深 8%），描边 :active 墨色填充；可点元素 hover 40ms 内反馈
2. **状态补全**：看板空列「○ 暂时没有单」；结算台「已入账」松绿对勾 SVG + 衬线金额放大闪现 220ms 后安定（PaidAmt）；收款加载态 650ms 细线进度条 + 按钮「入账中…」（PayProgress）
3. **数字排版**：全金额 tabular-nums + 衬线 0.015em 字距（.serif-amt）；价目今日价/昨日价/涨跌三列右对齐；涨跌 ▲▼ 配「涨跌 · 较昨日」表头批注
4. **主题深化**：价目报头式表头（今日价目 + 11月25日·星期三 + 示例价目徽记）；2 处 Long Cang 手写批注（看板概览「周六单最多，今天还不算忙」、价目纸类组「今日纸皮涨了 2 分，问的人明显多了」），全界面 ≤3 处
5. **无障碍**：全部输入框松绿聚焦描边（.mi-input :focus !important 破 inline style）；radio 选中松绿圆点本就明确；对比度未引入新色，保持 ≥4.5:1
6. **展示板构成**：板头报头化（2026年11月25日 · 编号 QS-D1-ADMIN · 定位句）；设备偏轴 40px 错落（窗口 1440→1400 补偿，总占位与溢出不变）

### admin 分文件重点

- 看板接单/完成：卡片跨列入列 250ms 淡入上移（仅首次交互后触发，首屏 8 卡不闪；touched 状态下发 animate）
- 价目调价弹层确认键：按压反馈同全按钮（松绿加深）
- 流水账柱条：进入模块才触发 scaleY(0→1) 入场增长，每组 520ms ease-out + 70ms 错峰（transform-box: fill-box，纯 transition）

### 走查发现并已修

- 第 3 轮整屏空白：reslot 改写箭头函数体少闭合 → 括号配平自检加入流程
- Playwright 交互截图抓到（静态截图看不出）：SerifAmt 为 inline-block，「加入明细」按钮与 72px 本行金额同行交叠 → amount 补 display:block
- 13:42 源码被旧离线产物覆盖 → 从上下文逐字重建，round-6 截图与 round-5 逐像素一致

### 终态

- Playwright 全链路 33 项（导航 5 模块 / 看板接单·完成·改时间·取消 / 结算台称重·明细·入账中·已入账·再开一单 / 价目调价·记录·发布 / 流水账柱条 / 设置添加品类·book 同源联动·改密码 / 圆角规范 4 项计算样式断言）全 PASS，控制台 0 报错
- design_lint 0 红灯（黄灯 12 处均为 brief 指定「A · B · C」中点用法，与定稿一致）
- offline.py 单文件化：dir-1-admin.offline.html（816KB，断网首屏像素差 0.6%）
- 复测脚本留存：design-demos/test_admin_interactions.py（独立 Playwright 实例，测完即关）

### 追加 · 圆角规范（2026-11-26 用户反馈后并入）

- R1 3px：全部细线按钮（看板接单/取消/完成/改时间、结算台加入明细/确认收款、价目调价/发布、设置编辑/添加品类/修改密码、弹层确认/取消）、modeTag、输入框（下划线式，圆角不可见但按级备案）
- R2 6px：弹窗 modalBox（调价/编辑/添加/改密码共用）
- R3 999px 胶囊：报头「示例价目」徽记；radio 圆点保持 50% 圆形（同属胶囊级）
- R0 0px：看板订单卡片（纸张块）、流水汇总行、价目/流水表格、全部分隔线与报头规则线
- BrowserWindow 设备框圆角不动；最大 6px，无大圆角卡片风
