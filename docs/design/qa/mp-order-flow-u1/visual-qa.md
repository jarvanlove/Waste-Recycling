# mp-order-flow-u1 下单与订单链路 Visual QA（对照 Golden m2/m3/m4/m6/m7/m8）

- 批准设计 Golden：`design-demos/polish-v1/mp.html`（提交 `37aee11` 第 5 轮精修稿，用户原话「设计稿通过，开始刀 3」）与 `design-demos/polish-v1/shots/final/*.png`
- 视觉 baseline：`dir-1`（保留不另起 U3，`UI_VISUAL_BASELINE.json` 未改）
- 视口：375×812（`device_scale_factor=1`，rpx 按 0.5 换算 px）
- 截图清单：
- `m2-sell-pick.png`（对照 Golden：m2）
- `m3-sell-booking.png`（对照 Golden：m3）
- `m4-sell-phone-error.png`（对照 Golden：m4）
- `m3b-sell-station.png`（对照 Golden：m2/m3 送到站分支）
- `m6-orders-list.png`（对照 Golden：m6）
- `m6b-orders-empty.png`（对照 Golden：空态扩展）
- `m7-order-detail-accepted.png`（对照 Golden：m7）
- `m8-order-detail-done.png`（对照 Golden：m8）
- `m8b-receipt-preview.png`（对照 Golden：m8 电子结算单预览）
- `m8c-saved-receipt-image.png`（对照 Golden：m8 保存结算单图片导出实物）

## 逐屏对照

- **m2 选品第 1 步（`m2-sell-pick.png` ↔ `m2.png`）**：上门收/送到站分段控件（选中态白底松绿字，44px 高）+ 单行横滑分类胶囊 + 选品列表（自绘圆角勾选框、选中行松绿浅底、数字输入框与 `−/+` 步进器 46px 高、`0.5` 步进、右侧约价实时算）。底部固定栏上方为一整行横向已选 chips（`纸板 12.5kg ×`、`塑料瓶 3kg ×` 可点删，不折行不重叠），下方左侧已选计数与 serif 总价 `¥16.00`、右侧主按钮「下一步：填预约 ›」。与 Golden 的差异：保留了一行紧凑的真实涨跌提示（`/api/prices/today` 与昨日价对比的真实 movers）。
- **m3 确认预约第 2 步（`m3-sell-booking.png` ↔ `m3.png`）**：导航标题切为「确认预约」；上门地址卡含地址簿标签、松绿粘贴条（一键拆整段地址）、详细地址输入框、`王女士` 与带电话图标的手机号并排两栏（无横向溢出，修复后实测 `scrollWidth=375`）；预约时间卡含今天/明天/后天三日期盒（已过时段灰化不可约）与三档时段（选中 14:00–17:00 松绿实底）；备注卡 + 盾牌提示；底部预估合计 + 提交预约。
- **m4 手机号缺失报错（`m4-sell-phone-error.png`）**：真实点击「提交预约」触发本地校验（非 mock），在顶部展示红底圆角常驻 banner（还差一项信息就能提交 / 请填写 11 位手机号…）、手机号输入框红框红底 + 上方红标 `联系手机号 *` + 下方红字原因、底部固定栏上方常驻 `提交前请补全：联系手机号` 摘要；截图等待 1.85s（瞬时 toast 消散后）拍摄，证明三处提示均为常驻而非一闪而过。服务端 422（如时段已过）同样写入常驻 banner 并滚至可见处。
- **送到站第 2 步（`m3b-sell-station.png`）**：切换 `mode=station` 后展示站点卡（拨打电话/导航按钮）、选填联系电话（数字键盘）、备注框，提交 `type="dropoff"`。
- **m6 订单列表（`m6-orders-list.png` ↔ `m6.png`）**：`全部 / 进行中 2 / 已完成 / 已取消` 四个 44px 高分段 tab；卡片依次展示已接单（松绿实底徽标）、待接单（浅底徽标）、已完成（`实付 ¥16.00`、`抹零 ¥0.32`）、底部紧凑已取消灰条（不隐藏取消单，也不给取消单显示误导金额）；卡片含类型 pill、摘要、预约/结算行、单号与「详情 › / 结算单 › / 取消订单」。空态（`m6b-orders-empty.png`）有自绘列表图标、「去卖废品」主按钮真实可点。列表分页走 `/api/orders/mine` 的 `status/page/page_size`。
- **m7 已接单详情（`m7-order-detail-accepted.png` ↔ `m7.png`）**：浅绿 hero（已接单 师傅按时上门 + 上门收标签 + 预约时段 + 单号）、6 格大 serif 核对码卡（点击可复制 6 位码，下方「也可直接报手机尾号 8890」）、站长联系卡（真实站点电话，拨打按钮 44px）、真实 `created_at/accepted_at` 服务进度时间轴、称重明细与预估合计、底部联系站长 + 改期入口（均真实拨号，无二义假按钮）。唯一差异为订阅消息按钮留待刀 5（见下）。
- **m8 已完成详情与电子结算单（`m8-order-detail-done.png` / `m8b-receipt-preview.png` / `m8c-saved-receipt-image.png` ↔ `m8.png`）**：深松绿渐变 hero（已完成 货款已结清 + 微信转账 pill + 实收金额 ¥16.00 + 结算时间）；称重明细卡含 `明细原价 ¥16.32` 与 `现场抹零 抹到整元 -¥0.32`；下方「电子结算单预览」纸面预览卡（虚线分隔、明细、抹零、实付大字、时间与地址）；底部 `分享`（`open-type="share"`）+ `保存结算单图片`。`m8c-saved-receipt-image.png` 是点击「保存结算单图片」按钮后由页面真实 `<canvas type="2d">` 绘制并经 `canvasToTempFilePath` / 相册授权链导出的原始 PNG（750px 宽，103KB），含品名单价、原价、抹零 `-¥0.32`、实付 ¥16.00、结算时间、站点名地址与联系电话 `13812345678`。已完成单已结清，不再展示核对码与进行式时间轴（与 Golden m8 一致）。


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
