# 管理端订单看板 + 称重结算台 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 站长在管理端完成日常闭环：看板接单/取消/改时间 → 结算台称重 → 确认收款入账（上门单完成 + 到店散客开单），小程序端看到实付与结算方式。

**Architecture:** FastAPI 新增 `/api/admin/orders/*`（X-Admin-Token）与填实 `/api/settlements` 存根；Vue3 管理端新增 OrdersView / SettlementView 两页，严格按 dir-1-admin.src.html 的 ordersStyles/deskStyles 实现；订单只有在结算台收款后才变 done（钱必入账）。小程序仅加"实付/结算方式"展示。

**Tech Stack:** FastAPI + SQLAlchemy 2 + pydantic v2；Vue3 + vitest；小程序 CommonJS utils + node 断言。

**Spec:** docs/superpowers/specs/2026-11-25-waste-recycling-agent-design.md（L70 settlements 表、L76 到店单一单到底、L92 称重结算台）

## Global Constraints

- 状态机 pending→accepted→done/cancelled；**done 只能由结算产生**（看板"完成"按钮跳转结算台预载该单，不直接改状态）
- 所有状态迁移用条件更新（`UPDATE ... WHERE status=期望前态`），rowcount=0 → 重读真实状态后 409/幂等 200（与 mp cancel 对称，防站长接单 vs 用户取消竞态）
- 行金额 = (unit_price × qty) quantize 0.01 ROUND_HALF_UP，> 99999999.99 → 422；unit_price 覆盖值必须 gt=0
- 金额 JSON 一律字符串；管理端 API 全部 X-Admin-Token（复用 deps.require_admin）
- 页面必须按原型：tokens 纸白 #FAFAF7 / 墨黑 #1A1A18 / 次级墨 #55534C / 松绿 #2F5D3A / hairline rgba(26,26,24,0.16) / R1 3px；金额 Noto Serif SC tabular-nums
- 测试隔离沿用 conftest 单事务夹具；订单/结算测试用 `test-` 前缀数据 + `_clear`
- 禁止启动本地 Docker；uvicorn 验证端口 8010/8011 避开开发端口

## 原型裁定（有意差异，交付时必须声明）

1. 看板"完成"= 跳转结算台预载该单（原型为直接改状态；真实系统钱必须入账）
2. 结算台"会员手机号"radio 不实现（V1 无会员体系），客户固定散客 —— UI 不放该区块
3. 到店散客单：type="walkin"、user_id=NULL、创建即 done + settlement；单号沿用统一 `R{yyyymmdd}-{id:04d}`（原型 QS 前缀不采用，避免两套单号）
4. 看板"已完成"列 = 今日有结算的订单；概览"已付"= 今日 settlements 合计
5. 改时间：客户端 6 时段循环（原型 SLOT_CYCLE 带时刻版）：今天上午/下午/晚上 + 明天上午/下午/晚上（时刻同 mp SLOTS）
6. 管理端取消仅 pending 且需二次确认弹窗（复用价目页 overlay modal 模式）
7. 库存流水（InventoryFlow）、流水账模块、会员体系均不在本切片
8. 完成时订单明细被实际称重明细**整体替换**（delete + recreate），settlement.amount=实际合计

## Review Focus

1. 站长 accept 与用户 cancel 并发：两个方向都必须条件更新，后到者 409 —— Task 1 测试用"先置 accepted 再 cancel / 先置 cancelled 再 accept"串行模拟
2. 对 pending/done/cancelled 单发起结算完成 → 409（必须 accepted）—— Task 2 测试
3. 结算行 unit_price=0 或负数、行金额溢出 → 422 —— Task 2 测试
4. walk-in 单不出现在任何 mp 用户的 /mine（user_id NULL）—— Task 2 测试
5. 今日摘要跨日：昨日 settlement 不计入今日 count/total —— Task 2 测试
6. 完成后 mp 端 detail 显示实际明细与实付（settled_amount 来自 Settlement，不是 items 合计）—— Task 2 测试
7. 看板对已取消单不再可见（三列均不含 cancelled）—— Task 1 测试

---

### Task 1: 管理端看板 API（列表 + 接单/取消/改时间）

**Files:**
- Create: `server/app/routers/admin_orders.py`
- Modify: `server/app/main.py`（include router，prefix `/api/admin/orders`，dependencies=[Depends(require_admin)]）
- Modify: `server/app/schemas.py`（BoardOrderOut / BoardOut / SlotUpdateIn）
- Test: `server/tests/test_admin_orders.py`

**Interfaces:**
- Consumes: `deps.require_admin`、`deps.get_current_user`（不涉及）、`orders._order_out` 的拼装思路
- Produces:
  - `GET /api/admin/orders/board` → `BoardOut{pending: list[BoardOrderOut], accepted: [...], done_today: [...], today_settled_count: int, today_settled_total: str}`
  - `BoardOrderOut{id, order_no, type, status, time_slot, address, created_at(str iso), summary(str "纸板 12.5kg、旧空调 ×1"), total_estimated(str), items: list[OrderItemOut]}`（items 供结算台预载，免去二次请求）
  - `POST /api/admin/orders/{id}/accept` → 200 OrderOut；非 pending → 409
  - `POST /api/admin/orders/{id}/cancel` → 200 OrderOut；非 pending → 409
  - `PUT /api/admin/orders/{id}/slot` body `SlotUpdateIn{time_slot: str(去空白后非空)}` → 200 OrderOut；非 pending/accepted → 409
  - done_today = 今日存在 Settlement 的订单（join Settlement.created_at >= 今日 0 点）；cancelled 不出现在任何列

- [ ] **Step 1: 写失败测试** `test_admin_orders.py`：
  - `test_board_requires_admin_token`（无 token 401）
  - `test_board_groups_and_excludes_cancelled`（造 pending/accepted/done(带今日 settlement)/cancelled 各一，断言三列归属与 cancelled 缺席、summary 文案、total_estimated 字符串）
  - `test_board_done_today_excludes_yesterday_settlement`（昨日 settlement 的单不进 done_today、不计入 today_settled_*）
  - `test_accept_pending_then_conflict`（accept 200→accepted；再 accept 409；对已 cancelled 单 accept 409）
  - `test_admin_cancel_pending_only`（pending 200；accepted 409）
  - `test_reslot_updates_and_rejects_done`（accepted 改时间 200 且值更新；空白 time_slot 422；done 409）
  测试数据复用 test_orders_mine 的 `_clear`/`_make_priced_category` 模式（复制到本文件，测试间不共享 import 私有 helper）
- [ ] **Step 2: 跑测试确认 RED**（404/501 类失败）
- [ ] **Step 3: 实现** `admin_orders.py`：`_board_order(db, order)` 拼 summary（weight→`{name} {weight}kg` trim 尾零、unit→`{name} ×{qty}`，"、"连接）；三个迁移端点全部条件更新（`update(Order).where(Order.id==..., Order.status==...)`，rowcount=0 → rollback → 重读 → 幂等/409）；schemas 加三个模型（time_slot 去空白校验同 OrderCreateIn 模式）
- [ ] **Step 4: 跑测试确认 GREEN + 全套 pytest 无回归**
- [ ] **Step 5: Commit** `feat(admin): order board API — list/accept/cancel/reslot with conditional transitions`

### Task 2: 结算 API + 小程序实付展示

**Files:**
- Modify: `server/app/routers/settlements.py`（填实存根）
- Modify: `server/app/schemas.py`（SettleItemIn / SettlementCreateIn / SettlementOut；OrderOut 加 `settled_amount: str|None`、`settle_method: str|None`）
- Modify: `server/app/routers/orders.py`（`_order_out` 联查 Settlement 填 settled 字段）
- Modify: `server/tests/test_routers.py`（移除 `("POST","/api/settlements")` 501 断言）
- Modify: `miniprogram/utils/order-view.js`、`miniprogram/pages/orders/orders.js`、`miniprogram/pages/order-detail/order-detail.wxml`
- Test: `server/tests/test_settlements.py`、`miniprogram/scripts/test-order-view.mjs`（追加）

**Interfaces:**
- Produces:
  - `POST /api/settlements`（require_admin）body `SettlementCreateIn{order_id: int|None, items: list[SettleItemIn](非空), method: Literal["wechat_transfer","cash"]}`；`SettleItemIn{category_id, weight|quantity 二选一(同 OrderItemIn 规则), unit_price: Decimal|None(gt=0, 覆盖今日价)}`
    - `order_id=None`（到店散客）：建 Order(type="walkin", status="done", user_id=None, order_no 同规则) + 明细 + Settlement(amount=合计)
    - `order_id` 给出（上门单完成）：单必须 accepted 否则 409；明细**整体替换**为实际称重；status→done（条件更新 where status="accepted"）；Settlement(amount=合计)
    - 返回 `SettlementOut{order_id, order_no, amount(str), method}`
  - `GET /api/settlements/today`（require_admin）→ `{count: int, total: str}`
  - `OrderOut.settled_amount/settle_method`：有 Settlement 时填（method 原值），否则 null
  - mp `order-view.js` 新增 `amountView(order)` → `{label: "实付"|"预估", value}`（有 settled_amount 用实付）；detail 结算区：有结算时显示 结算方式（wechat_transfer→微信转账/cash→现金）+ 实付金额
- [ ] **Step 1: 写失败测试** `test_settlements.py`：
  - `test_settle_requires_admin`（401）
  - `test_walkin_settlement_creates_done_order`（200；Order type=walkin/status=done/user_id None；Settlement amount 字符串；行金额 half-up）
  - `test_walkin_order_not_in_any_mine`（walk-in 后任意 openid GET /mine 不含该单）
  - `test_complete_accepted_order_replaces_items`（下单→accept→结算：明细被替换为实际值、status done、settled_amount 正确；mp 视角 GET /api/orders/{id} 的 settled_amount/settle_method 有值）
  - `test_complete_rejects_non_accepted`（pending/done/cancelled 各 409）
  - `test_unit_price_override_and_zero_rejected`（覆盖价生效；0/负数 422；行金额溢出 422）
  - `test_today_summary_excludes_yesterday`（昨日 settlement 不计入）
  - mp：test-order-view.mjs 追加 `amountView` 断言（有/无 settled_amount 两分支）
- [ ] **Step 2: 确认 RED**
- [ ] **Step 3: 实现** settlements.py（复用 orders.py 的快照/校验模式：无价品类 422、类型匹配 422、金额上限 422；unit_price 覆盖时不查价目）；orders.py `_order_out` 联查 Settlement；schemas；mp 三处（orders.js amountLabel/total 改用 amountView；detail wxml 结算区加 结算方式/实付 行，仅 settled 时显示）
- [ ] **Step 4: 全套 pytest + 全部 mp node 断言 GREEN**
- [ ] **Step 5: Commit** `feat(settlements): walk-in & completion settlement APIs + mp paid display`

### Task 3: 管理端订单看板页（按原型）

**Files:**
- Create: `admin/src/views/OrdersView.vue`、`admin/src/api/orders.ts`
- Modify: `admin/src/router/index.ts`（/orders）、`admin/src/App.vue`（导航加 订单看板，置价目表前）
- Test: `admin/src/views/__tests__/OrdersView.spec.ts`

**Interfaces:**
- Consumes: Task 1 全部端点；`api/http.ts` 现有 axios 实例（X-Admin-Token 拦截器已有）
- Produces: 路由 `/orders`；`api/orders.ts`: `fetchBoard() / acceptOrder(id) / cancelOrder(id) / updateSlot(id, slot)`

- [ ] **Step 1: 写失败测试**（vi.mock api 层，模式同 PricesView.spec）：三列渲染与计数、空列"○ 暂时没有单"、pending 卡有 接单/取消、accepted 卡有 完成/改时间、done 卡"已入账 · 详见流水账"、概览行数字、取消弹确认框、改时间循环到下一时段并调用 PUT
- [ ] **Step 2: RED** → **Step 3: 实现**（布局/样式逐行对照 dir-1-admin.src.html L388-517：三列 flex、卡片 hairline 边框、SerifAmt 绿金额、done 卡墨色金额、按钮 44px 高 R1；跨列移动 250ms 淡入上移动画；完成按钮 `router.push({path:'/desk', query:{order:id}})`；SLOT_CYCLE 常量按原型裁定 5）→ **Step 4: GREEN + 全部 admin 测试** → **Step 5: Commit** `feat(admin): orders board view per prototype`

### Task 4: 管理端称重结算台页（按原型）

**Files:**
- Create: `admin/src/views/SettlementView.vue`、`admin/src/api/settlements.ts`
- Modify: `admin/src/router/index.ts`（/desk）、`admin/src/App.vue`（导航加 称重结算台）
- Test: `admin/src/views/__tests__/SettlementView.spec.ts`

**Interfaces:**
- Consumes: `/api/prices/today`（左栏品类树）、Task 1 board 单查（预载）、Task 2 `POST /api/settlements` 与 `GET /api/settlements/today`
- Produces: 路由 `/desk`（支持 `?order=<id>` 预载上门单）；`api/settlements.ts`: `createSettlement(payload) / fetchTodaySummary()`

- [ ] **Step 1: 写失败测试**：左栏选中品类绿线、大输入实时算行金额（与服务端同 half-up）、加入明细/删行/合计、结算方式 radio、确认收款调 API 后显示"已入账"盒（单号/实付/方式）、再开一单重置、今日摘要刷新、`?order=` 预载明细且确认收款带 order_id
- [ ] **Step 2: RED** → **Step 3: 实现**（逐行对照 L520-780 deskStyles：三栏 250/flex/330、衬线 56px 大输入、72px 绿金额、650ms 细线进度条、已入账 ✓ 圆图标；客户区块按裁定 2 省略；行金额复用与 mp 相同的整数分运算——在 admin 侧写同规则小函数并入测试）→ **Step 4: GREEN + 全部 admin 测试** → **Step 5: Commit** `feat(admin): settlement desk view per prototype`

### Task 5: 集成验收 + UI 治理 + CHANGELOG

**Files:**
- Modify: `scripts/verify-orders.sh`（追加看板/结算回环：下单→admin 接单→结算完成→mp 端实付可见；walk-in 开单；401 检查）
- Create: `qa/admin-desk/`（impl/proto 截图 + visual-qa.md + accessibility.md）
- Modify: `CHANGELOG.md`（[0.4.0-admin-desk]）

- [ ] **Step 1: verify-orders.sh 扩展并全绿**（含三端套件）
- [ ] **Step 2: UI 治理**：`otw.py ui assess/init --task-id admin-desk-u1`（U1，dir-1 基线）→ Playwright 截图两页 vs 原型并排 → record-evidence → `ui check --phase close`
- [ ] **Step 3: CHANGELOG [0.4.0-admin-desk]**（功能/设计原理/注意事项含 8 条原型裁定）
- [ ] **Step 4: Commit** `chore: admin desk slice integration verified + changelog 0.4.0`
