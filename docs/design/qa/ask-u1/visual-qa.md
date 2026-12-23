# ask-u1 问一问 Visual QA（对照 Golden m5）

- 批准设计 Golden：`design-demos/polish-v1/mp.html`（提交 `37aee11` 第 5 轮精修稿，用户原话「设计稿通过，开始刀 3」）与 `design-demos/polish-v1/shots/final/*.png`
- 视觉 baseline：`dir-1`（保留不另起 U3，`UI_VISUAL_BASELINE.json` 未改）
- 视口：375×812（`device_scale_factor=1`，rpx 按 0.5 换算 px）
- 截图清单：
- `m5-ask.png`（对照 Golden：m5）

## 逐屏对照

- **欢迎气泡 + 推荐 chips**（`m5-ask.png` ↔ `m5.png`）：纸白大圆角气泡（`36rpx 36rpx 36rpx 8rpx`），文案不编造涨跌幅，明示当前价目日期；下方 `旧空调报价 / 今日纸价 / 查我的订单` 三个 chips 点击即发（截图即点击第一个 chip 的真实结果）。
- **用户气泡**：松绿实底白字大圆角（`36rpx 36rpx 8rpx 36rpx`），与 Golden 一致。
- **估价草稿卡**：标题按真实价目日期生成（`按今天（12月23日）价目帮您估算：`）、明细行 `旧空调 × 1` 与预估金额、松绿全宽「带入清单去下单」按钮（高度 44px）；点击后 `storage.sell_prefill` 严格三键预填并跳下单页，卡片状态变「已填进下单页」防重复带错。
- **查单订单卡**：发送 `查一下我的订单 <真实单号>` 后，Agent 返回 `order_card` 结构化字段，渲染白底圆角卡（`预约单 <单号>` + `已接单` 徽标 + 预约时段与 6 位核销码 + 金额 + 「查看订单详情 ›」），点击跳 `order-detail?id=...`。域外问题（`out_of_domain=true`）回复下方会附带「去上门收 / 去送到站」两个可点快捷按钮（`test-ask-page.mjs` 第 6 块已断言）。
- **底部输入栏**：圆角胶囊输入框 + 92rpx（46px）松绿渐变圆形发送按钮（自绘白色 SVG 纸飞机图标），停在底部安全区。

有意差异：Golden m5 演示对话文本中的「旧空调挂机 + 20 斤纸箱 ¥158.00」是设计稿静态文案；实现使用纯规则引擎真实报价结果（按台 ¥150.00/台），保证金额与后端价目表严格一致、不做假报价。


## 有意差异与刀次边界（非缺陷，按批准范围执行）

1. **原生导航栏与原生 tabBar**：状态栏/微信胶囊/返回箭头/底部 tab 由微信原生层渲染，不在 WXML 重复画假 statusbar 或假胶囊；本托架壳层仅作等尺寸（44px 导航栏、54px tabBar）模拟，tabBar 图标使用真实生成的 `miniprogram/assets/tabbar/*.png`（81×81px）。
2. **站长姓名不虚构**：Golden m7 中的「王师傅」属设计稿示意姓名，实现统一显示真实站点名 + 角色（`仓笑　站长`），头像取站名首字「仓」，绝不写死虚构姓名。站长电话通过 `onShow` 调 `loadSite` 拉取 `/api/site` 实时填充（非本地兜底常量），支持一键拨打。
3. **订阅消息按钮刀 5 开放**：Golden m7 的「开启接单与进度微信提醒」依赖 `wx.requestSubscribeMessage` 与后端模板配置（刀 5 0.25.0），本刀不放点了没反应的假按钮，WXML 已留位置注释。
4. **欠款卡刀 5 落地**：Golden m9 的「我的欠款 ¥35.50」依赖刀 5 赊账台账接口，本刀在 `mine` 留注释位置，不放演示欠款假数据。
5. **单号与价格来自真实临时库**：单号为服务端生成的 `R20261223-XXXX` 格式，价格、涨跌（纸板 ▲0.05、塑料瓶 ▲0.10、废铁 ▼0.10）、6 位核销码、手机尾号、抹零 `-¥0.32` 均为隔离临时库 `waste_recycling_verify_*` 经真实 HTTP API 造数后的接口回执；采集结束临时库已强删，开发库零写入。

## 证据生成方式（可复现）

- 托架代码长期维护于 `qa/mp-harness/`（`build_runtime.py` 将真实 `miniprogram/**/*.js` 打包 CommonJS、拼合 `app.wxss + 页面 wxss` 并把 `rpx` 按 `0.5` 转 `px`；`runtime.js` 解析真实 WXML 并执行真实 `Page` 逻辑）。
- 后端为独立空闲端口 uvicorn，环境变量 `DATABASE_URL` 指向一次性临时库、`MOCK_LOGIN_ENABLED=true`、`llm_provider="rule"`（纯本地规则引擎，无外呼 LLM、零外部网络依赖），`serve.py` 只代理到该临时端口且硬拒 8000 开发库端口。
- 浏览器为 Playwright Chromium，视口 `375×812`、`device_scale_factor=1`，所有交互通过真实 DOM `click`/`fill`（触发 `bindtap`/`bindinput`）驱动，非静态 HTML 替身。
- 复现命令（需本机已装 Python Playwright）：`python qa/mp-harness/capture.py`。


## 人工复核结论

全部截图已逐张由实现者打开肉眼比对 Golden，并修复了首轮发现的 6 类真实问题后重拍确认：① 首页 16 项全铺导致首屏看不到问一问/送到站（改默认 6 项+展开全部）；② 预约第 2 步两栏 flex 最小内容宽度撑出 `scrollWidth=383` 横向溢出（修复为 375）；③ H5 UA 默认 input 黑边框/textarea 焦点框干扰（托架按真机 WXSS 外观重置）；④ 下单页底部 chips 折行重叠总价（改为整行横滑）；⑤ 详情页站点电话未拉服务端导致显示「暂未填写电话」与导出图缺电话（`onShow` 拉 `/api/site` 并同步重建结算单模型）；⑥ 首页胶囊折行与部分按钮热区 <44px（已抬至 44px+）。
