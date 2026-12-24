# 0.26.1 Accessibility 证据

- 原生控件铁律：管理端无 `<select>`、无 `type="number"`、无 `type="search"`、无 `type="date"`（DatePicker 内部为 `type="text" inputmode` 普通文本框 + 自绘按钮日历，实测 `input[type="date"]` 数量为 0）。
- 字号：管理端 1440px 下全部 7 个实测状态可见纯文本元素 `fontSize >= 12px`（`smallCount = 0`，明细见 `browser-check.json`）；小程序 375px 下 10 个状态可见文字 `>= 12px`（即 `>= 24rpx`，`below12px = 0`）。DatePicker 日格字号 13px、星期与底部按钮 12px，日格高度 32px。
- 禁用按钮对比与透明度：所有 `button:disabled` 的 `opacity` 均为 `1`（`lowOp = []`）；小程序卖废品禁用时段 `.slot-off` 改实色 `#efefe9` 底 + `#7d7c74` 字、`.btn-dim` 改实色 `#5a7a63` 白字；欠款禁用导出为 `#F3F4F0` 底 + `#555B53` 字。
- 键盘可达与 ARIA：设置页 Tab 使用 `role="tablist"` / `role="tab"` / `aria-selected` / `aria-controls` 与 `role="tabpanel"` + `aria-labelledby`，左右方向键循环移动焦点并切换面板（Playwright 实测 ArrowRight 从品类切到引擎成功）；DatePicker 日历按钮有 `aria-label`、`aria-haspopup="dialog"`、`aria-expanded`，弹层 `role="dialog"`，切月按钮有 `aria-label="上个月/下个月"`，日格 `aria-label="YYYY-MM-DD"` 且非当月格 `tabindex="-1"`，Esc 关闭并焦点回输入框、点击外部关闭，焦点态有 2px 松绿 outline。
- 触控热区：小程序步进器视觉 64rpx×64rpx 并用 `::after` 上下各扩 14rpx 热区（总高约 92rpx），取消/保存按钮 `min-height: 88rpx` 等宽撑满；管理端设置 Tab 与日期按钮高度均 ≥36px（桌面鼠标为主，日期日历按钮 36×36px）。
- 横向溢出：管理端 1440px 与 390px 下 `document.documentElement.scrollWidth === innerWidth`；小程序 375px 下 `scrollWidth === clientWidth === 375`（实测脚本与 JSON 记录在本目录）。
- 局限如实说明：微信开发者工具 CLI 服务端口当前处于关闭状态，未擅自修改用户工具配置；小程序证据来自隔离临时库上的 WXML/WXSS/JS 托架渲染 + mjs 逻辑测试（含 `wx.setNavigationBarTitle` 标题断言），未直接截取微信模拟器原生渲染画面。
