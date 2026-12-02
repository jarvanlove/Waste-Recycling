# 下单链路切片 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (native) to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 用户在小程序完成"选品类/估重 → 选上门或送到站 → 提交订单 → 订单列表/详情跟踪 → 取消待接单"，服务端真实落库（价格快照 + 单号 + 状态机起点）。

**Architecture:** 复用价目切片的模式：FastAPI 路由 + 单事务测试；小程序纯函数抽 utils/ 用 node 断言；页面逐区块对照 dir-1-mp-pages.html 原型（01 下单页 L1125-1751 / 02 订单列表 L1753-1957 / 03 订单详情 L1958-2278）。管理端本切片不动。

**Tech Stack:** FastAPI + SQLAlchemy 2 + pytest；微信原生小程序（CommonJS utils + node .mjs 断言）。

**Spec:** `docs/superpowers/specs/2026-11-25-waste-recycling-agent-design.md` §6 数据模型 / §7 页面清单 / 订单状态机（L74-80）

## Global Constraints

- 订单状态机（spec L75）：上门单 待接单(pending) → 已接单(accepted) → 已完成(done) / 已取消(cancelled)；本切片只产生 pending 与 cancelled（接单/完成属管理端切片）
- 计价规则（spec L80）：明细快照下单时的当日价（含历史回退），页面金额一律标注"预估，以实际称重日价目结算"
- `user_id` 经 X-Openid 头识别（mock 登录），POST/mine/detail/cancel 必须非空 openid，否则 401；只能看/取消自己的单
- 金额 Numeric(10,2)，JSON 序列化为字符串；amount = 单价 × 估重/数量，ROUND_HALF_UP 两位
- 页面视觉逐区块对照原型；tokens：纸白 #FAFAF7 / 墨黑 #1A1A18 / 松绿 #2F5D3A（只给价格、主按钮、选中态）/ R1 3px / R3 999px / 金额衬线 tabular-nums
- 测试隔离沿用 conftest 单事务模式，绝不 drop_all；mp wxss 禁 `//` 注释
- 不启动 Docker；本机 PG + uvicorn + node 直跑

## Review Focus

1. **同品类重复提交**（items 数组两个相同 category_id）→ 422，不静默合并
2. **未定价品类下单**（今日与历史都无价）→ 422 明示"该品类暂未定价"，不得产生 0 元明细
3. **跨天快照**：昨日价目回退场景下快照 unit_price 必须是回退价（与 /api/prices/today 同源）
4. **他人订单**：detail/cancel 用别人 openid 访问 → 404（不泄露存在性）
5. **取消并发/重复**：重复取消已取消单 → 幂等返回当前状态；取消已接单/已完成 → 409

## 原型裁定（有意差异，实现时照此执行）

- **地址簿 → 手输一行**：原型是地址簿单选（家/父母家），但地址簿属"我的"模块（spec §7.4），后端无表。本切片上门地址为手输文本（沿用 addrRow 视觉），差异在交付说明点名
- **导航前往 → 复制地址**：无站点坐标数据，导航按钮改为复制站点地址到剪贴板 + 提示，不做假坐标
- **站点信息/时段为客户端常量**：站名/地址/营业时间、3 个时段（今天上午 9:00–12:00 / 今天下午 14:00–17:00 / 今天晚上 18:00–20:00）写在 mp `config.js`；服务端存字符串不校验时段已过
- **手写便签（今日纸皮涨了 2 分）不实现**（示例文案，同价目切片裁定）；但下单页顶部"涨跌速览行"用 prev_price 真实计算（最大涨幅/跌幅各一条，无为空）
- **结算信息区**：本切片无结算，详情页显示"待站长称重结算"，不伪造已入账

---

### Task 1: 服务端下单 API（POST /api/orders）

**Files:**
- Modify: `server/app/schemas.py`（OrderCreateIn/OrderItemIn/OrderOut/OrderItemOut）
- Modify: `server/app/routers/orders.py`（替换 501 桩）
- Modify: `server/app/models/entities.py:46`（OrderItem.weight 注解 float→Decimal，本切片要序列化 weight，原 deferred minor 顺势修）
- Test: `server/tests/test_orders_create.py`

**Interfaces:**
- Consumes: `app.routers.prices._latest_price_list`（取当日/回退价目）、`require_admin` 不涉及
- Produces:
  - `POST /api/orders` 请求 `{type: "pickup"|"dropoff", time_slot?: str, address?: str, items: [{category_id: int, weight?: str, quantity?: int}]}` → 200 `OrderOut`
  - `OrderOut = {id, order_no, type, status, time_slot, address, created_at, items: [OrderItemOut], total_estimated: str}`
  - `OrderItemOut = {category_id, category_name, pricing_type, weight: str|null, quantity: int|null, unit_price: str, amount: str, unit: str}`（unit: weight→"kg"/unit→"台"）
  - 依赖 `get_current_user`（X-Openid get-or-create User，空 → 401），放在 `app/deps.py`

- [ ] **Step 1: 写失败测试** `test_orders_create.py`：
  - `test_create_pickup_order_snapshots_today_price`：造品类+今日价目（纸板 0.80/kg、旧空调 150/台），POST pickup（address+time_slot+两项明细）→ 200；order_no 匹配 `^R\d{8}-\d{4}$`；status=="pending"；明细 pricing_type/unit_price/amount 快照正确（0.80×12.5="10.00"）；unit_price/weight/amount 均为字符串；User 表按 openid 新增一行
  - `test_create_dropoff_order_without_address`：dropoff 无 address/time_slot → 200，两字段为 null
  - `test_price_snapshot_falls_back_to_latest_list`：只有昨日价目时下单，快照用昨日价
  - `test_validation_errors`：空 items 422；weight="0"/负数 422；weight 品类传 quantity 422（或忽略？裁定：422 明确）；unit 品类 quantity=0/1.5 422；未知 category_id 404；重复 category_id 422；pickup 缺 address 或 time_slot 422
  - `test_unpriced_category_rejected`：品类无任何价目 → 422 且 detail 含"暂未定价"
  - `test_requires_openid`：无 X-Openid → 401
- [ ] **Step 2: 运行确认 RED**（`pytest tests/test_orders_create.py -x`，501/404 失败）
- [ ] **Step 3: 实现**
  - `deps.py` 加 `get_current_user(x_openid: str = Header(default=""), db=Depends(get_db)) -> User`：空 openid 401；按 openid 查 User，无则创建（flush）
  - schemas：`OrderItemIn` 用 model_validator 按品类类型校验在路由做（schema 只做形状：weight: Decimal|None = Field(None, gt=0, max_digits=10, decimal_places=2)，quantity: int|None = Field(None, gt=0, le=9999)）；`OrderCreateIn` validator：items 非空、category_id 不重复、type 为 pickup/dropoff
  - 路由：取 `_latest_price_list(db, today)` 建 `{category_id: PriceItem}` 映射；逐明细校验（品类存在且为叶子 404；weight 品类必须有 weight 且无 quantity；unit 反之；无快照价 422）；amount = (unit_price × weight_or_qty).quantize(0.01, ROUND_HALF_UP)；建 Order(status="pending", order_no 先空) flush 后用 `f"R{date:%Y%m%d}-{order.id:04d}"` 回填；commit 返回 OrderOut
  - weight 注解改 `Mapped[Decimal | None]`
- [ ] **Step 4: 运行确认 GREEN + 全量 pytest**
- [ ] **Step 5: Commit** `feat(orders): create order API with price snapshot + mock-openid user`

### Task 2: 我的订单查询与取消（GET mine / GET {id} / POST {id}/cancel）

**Files:**
- Modify: `server/app/routers/orders.py`
- Test: `server/tests/test_orders_mine.py`

**Interfaces:**
- Consumes: Task 1 的 `get_current_user`、`OrderOut`
- Produces:
  - `GET /api/orders/mine` → `{items: [OrderOut]}` 仅本人、created_at 倒序
  - `GET /api/orders/{order_id}` → `OrderOut`；非本人/不存在 → 404
  - `POST /api/orders/{order_id}/cancel` → `OrderOut`；pending→cancelled；已 cancelled 幂等返回；accepted/done → 409；非本人 → 404

- [ ] **Step 1: 写失败测试**：两个 openid 各下两单；mine 只回自己的、倒序、total_estimated 正确；detail 他人单 404；cancel pending → status cancelled；重复 cancel 幂等 200；cancel 他人单 404
- [ ] **Step 2: RED 确认**
- [ ] **Step 3: 实现**（查询 join items；ownership 过滤 user_id）
- [ ] **Step 4: GREEN + 全量 pytest**
- [ ] **Step 5: Commit** `feat(orders): my orders list, detail, cancel`

### Task 3: 小程序下单页（pages/sell）按原型

**Files:**
- Create: `miniprogram/utils/order-form.js`（纯函数：togglePick/setQty 校验/buildItems/estimatedTotal/topMovers）
- Create: `miniprogram/scripts/test-order-form.mjs`
- Modify: `miniprogram/pages/sell/sell.{js,wxml,wxss,json}`
- Modify: `miniprogram/config.js`（SITE/SLOTS 常量）

**Interfaces:**
- Consumes: `GET /api/prices/today`（items 含 prev_price）、`POST /api/orders`（Task 1）、首页 `?mode=door|station` 参数
- Produces: `order-form.js` 导出 `{ togglePick(picked, name), setQty(picked, name, v), buildItems(picked, priceMap), estimatedTotal(items), topMovers(items) }`；提交成功后 `wx.switchTab` 到订单页

- [ ] **Step 1: 写失败 node 断言** `test-order-form.mjs`：勾选/取消；qty 只允许 `/^\d*\.?\d*$/`；buildItems 过滤 qty≤0 并区分 weight/quantity 字段；estimatedTotal 两位小数字符串；topMovers 返回最大涨/跌各一条（无涨跌返回空）
- [ ] **Step 2: RED 确认**（node 直跑）
- [ ] **Step 3: 实现 order-form.js + sell 页**：结构对照原型 L1385-1751 —— 节头(今日价目·选品类填估重+日期+徽记) → 涨跌速览行 → 分组 checkbox 行 + 选中展开估重/数量输入行（衬线输入 + 约 ¥小计）→ 回收方式 tabs（上门收/送到站）→ 上门：时段 chips + 手输地址行；送到站：站点卡片 + 复制地址按钮 → 脚注 → 底部固定条（预估金额衬线 26px 绿 + 以实际称重日价为准 + 提交订单，total≤0 灰禁用）。onLoad 读 `options.mode` 预选。提交失败 toast，成功 switchTab 订单页
- [ ] **Step 4: node 断言 GREEN + check-structure 通过**
- [ ] **Step 5: Commit** `feat(mp): sell page per prototype — pick/weigh, mode tabs, slots, submit`

### Task 4: 小程序订单列表 + 详情页按原型

**Files:**
- Create: `miniprogram/utils/order-view.js`（纯函数：groupByStatus/summaryLine/statusMeta）
- Create: `miniprogram/scripts/test-order-view.mjs`
- Modify: `miniprogram/pages/orders/orders.{js,wxml,wxss,json}`
- Modify: `miniprogram/pages/order-detail/order-detail.{js,wxml,wxss,json}`

**Interfaces:**
- Consumes: Task 2 三个端点
- Produces: `order-view.js` 导出 `{ groupByStatus(orders), summaryLine(order), statusMeta(status) }`；statusMeta 映射 pending 待接单(绿)/accepted 已接单(墨)/done 已完成(灰)/cancelled 已取消(灰)

- [ ] **Step 1: 写失败 node 断言**：分组顺序 待接单→已接单→已完成→已取消；summaryLine 按重 "纸板 12.5kg"、按件 "旧空调 ×1"、顿号相连；statusMeta 四态文案与色值
- [ ] **Step 2: RED → Step 3: 实现 → Step 4: GREEN**
  - 列表页：节头(我的订单+报价以实际称重日为准) → 状态分组卡片（摘要/单号/方式·时段/预估金额/时间），pending 卡有"取消"描边小钮（点击确认后调 cancel）→ 空态"还没有订单/去首页「卖废品」下一单" → 脚注；onShow 重载 + _reqSeq 竞态防护（沿用 home 模式）；点卡片 navigateTo 详情
  - 详情页：单号/状态/方式(上门收·时段 | 送到站·青山回收站)/地址 → 明细行(品类+估重或数量+×单价+约¥) 标注"按今日价预估" → 结算信息（结算状态：待站长称重结算）→ 脚注"页面金额为按今日价目的预估…"；pending 显示取消按钮
- [ ] **Step 5: Commit** `feat(mp): orders list + detail pages per prototype`

### Task 5: 集成验收 + 治理证据 + CHANGELOG

**Files:**
- Create: `scripts/verify-orders.sh`（仿 verify-prices.sh：pg_isready→迁移→种子→uvicorn→带 X-Openid 下单/查询/取消回环→node 断言→pytest→admin 套件回归）
- Modify: `CHANGELOG.md`（[0.3.0-orders]）
- Create: `docs/design/ui-tasks/mp-order-flow-u1.yaml` + `qa/orders-flow/`（截图/预览托架/visual-qa/accessibility）
- Modify: `scripts/verify-prices.sh` 不动，确认仍通过

- [ ] **Step 1: verify-orders.sh 全绿**（含 verify-prices.sh 回归）
- [ ] **Step 2: UI 治理**：`otw.py ui assess/init --task-id mp-order-flow-u1`（U1，沿用 dir-1 基线）→ sell/orders 预览托架截图 vs 原型并排 → record-evidence → `ui check --phase close`
- [ ] **Step 3: CHANGELOG [0.3.0-orders]**（功能/设计原理/注意事项含原型裁定差异）
- [ ] **Step 4: Commit** `chore: orders slice integration verified + changelog 0.3.0`

## Self-Review 记录

- Spec 覆盖：§7 小程序 1-3 页（首页已做/下单/订单列表详情）；§6 状态机起点与取消；"我的/地址簿/结算记录"不在本切片（后续切片）
- 类型一致性：OrderOut/OrderItemOut 在 Task 1 定义，Task 2 复用；mp utils 接口在 Task 3/4 各自独立
- Review Focus 5 条均已落到 Task 1/2 的测试步骤
