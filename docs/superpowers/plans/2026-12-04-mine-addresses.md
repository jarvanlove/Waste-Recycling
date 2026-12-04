# 我的 + 地址簿 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 小程序"我的"页按原型落地（用户行/地址管理/结算记录/关于），地址簿 CRUD API，下单页地址从手输升级为地址簿选择（补 0.3.0 原型裁定差异）。

**Architecture:** 新表 `addresses`（user_id/tag/text/contact）+ mp 端 CRUD API（X-Openid）；`OrderOut` 补 `settled_at` 供结算记录显示结算日；mine 页与 sell 页地址区按 dir-1-mp 原型实现，纯逻辑沉 `utils/mine-view.js` 由 node 断言覆盖。

**Tech Stack:** FastAPI + SQLAlchemy 2 + Alembic（server）；微信原生小程序 + node 断言脚本（mp）。

**Spec:** `docs/superpowers/specs/2026-11-25-waste-recycling-agent-design.md`（L65 users 地址簿；L88 我的：地址管理、结算记录）

**原型:** `design-demos/dir-1-mp-pages.html`（05 · 我的 L2545+；sell 页地址 radio 列表 L1700-1725；ADDRESSES 结构 L867-875）

## Global Constraints

- mp API 走 X-Openid（ensureLogin 已每装机唯一）；无 openid 一律 401；归属校验 404 不 403
- 金额 Numeric(10,2) 字符串序列化；测试单事务隔离，`_clear` 先删子表再删父表；绝不 drop_all
- 页面必须按原型实现：逐区块对照原型源文件；mp 截图证据走托架（真实 API+真实 wxss，沿用 qa/orders-flow/build-previews.mjs 模式）
- 本地禁止 Docker；`export PATH="/c/Work/application/NodeJs:$PATH"` 每次 Bash 调用都要
- UI 治理：U1，`--task-id mine-u1 --level U1`

## 范围裁定（预登记，执行时入 ledger）

1. **下单地址格式**：选中地址簿条目时 `address = "{text} · {contact}"`——与流水账摘要 `·` 切分协同（0.5.0 隐私修复的正向数据源），联系人电话有固定位置。
2. **地址簿为空时 sell 页保留手输一行**（原型只有 radio 列表；空簿新用户否则无法下上门单）。有地址时 radio 列表 + 末项"其他地址（手输）"展开输入框——有意差异。
3. **地址删除为有意差异**（原型无删除入口；错录无法清除不可接受）：行内删除 + wx.showModal 二次确认。
4. **用户行副标题**：V1 无微信手机号授权，无 phone 时不显示"手机尾号"行（不伪造"示例用户"）；头像"青"+"微信用户"按原型。
5. **结算记录 = 已结算订单**（settled_at 日期 + 明细摘要 + 实付 + 方式），节注"线下结算 · 系统记账"按原型；`OrderOut` 补 `settled_at`。
6. **地址上限 10 条**（422"地址最多保存 10 条"）；tag/text/contact 均 strip 非空，tag ≤8 字、text ≤120 字、contact ≤40 字。
7. 关于区（营业时间/站点地址）取 `miniprogram/config.js` SITE 常量；昵称/头像授权、手机号授权不在本切片。

## Review Focus

- 他人地址删除/枚举 → 404 不泄露存在性
- 地址上限边界：第 10 条成功、第 11 条 422
- settled_at 为 NULL 的老 done 单（无结算）不进结算记录
- sell 页选中地址后切换"送到站"再切回，选中态与手输内容不串
- 空地址簿 + 上门模式提交：手输为空仍 422（沿用现校验）
- contact 含 `·` 时流水摘要切分仍只取 text 头段（server 已有测试模式，本切片不破坏）

---

### Task 1: Address 模型 + 地址簿 API + OrderOut.settled_at

**Files:**
- Modify: `server/app/models/entities.py`（User 后加 Address）
- Create: `server/alembic/versions/xxxx_add_addresses.py`
- Modify: `server/app/schemas.py`（AddressIn/AddressOut/AddressesOut；OrderOut += settled_at）
- Create: `server/app/routers/addresses.py`
- Modify: `server/app/routers/orders.py`（_order_out 填 settled_at——查最新结算处已有关联查询，顺带取值）
- Modify: `server/app/main.py`（mp 路由，X-Openid 依赖在端点内如 orders.py 模式）
- Test: `server/tests/test_addresses.py`

**Interfaces:**
- Produces: `GET /api/addresses → {items: [{id, tag, text, contact}]}`（按创建序）；`POST /api/addresses {tag, text, contact} → AddressOut`（>10 条 422）；`DELETE /api/addresses/{id} → {"ok": true}`（他人 404）；`OrderOut.settled_at: str | None`（最新结算 created_at iso，无结算 null）。Task 2/3 消费。

- [ ] **Step 1: 写失败测试** `server/tests/test_addresses.py`

```python
def test_address_crud_roundtrip(client, db_connection):
    _clear(db_connection)  # 含 delete(Address)
    resp = client.post("/api/addresses", headers=H, json={
        "tag": "家", "text": "青山区 建设一路 128 号 3 栋 502", "contact": "陈女士 · 13800003721"})
    assert resp.status_code == 200, resp.text
    aid = resp.json()["id"]
    items = client.get("/api/addresses", headers=H).json()["items"]
    assert [a["id"] for a in items] == [aid]
    assert client.delete(f"/api/addresses/{aid}", headers=H).json() == {"ok": True}
    assert client.get("/api/addresses", headers=H).json()["items"] == []

def test_address_validation_and_limit(client, db_connection):
    _clear(db_connection)
    for bad in ({"tag": " ", "text": "x", "contact": "y"},
                {"tag": "家", "text": "", "contact": "y"},
                {"tag": "家", "text": "x", "contact": "  "}):
        assert client.post("/api/addresses", headers=H, json=bad).status_code == 422
    for i in range(10):
        assert client.post("/api/addresses", headers=H,
                           json={"tag": f"址{i}", "text": "某址", "contact": "某人"}).status_code == 200
    resp = client.post("/api/addresses", headers=H, json={"tag": "第十一", "text": "x", "contact": "y"})
    assert resp.status_code == 422 and "10" in resp.json()["detail"]

def test_address_ownership_and_auth(client, db_connection):
    _clear(db_connection)
    aid = client.post("/api/addresses", headers=H,
                      json={"tag": "家", "text": "某址", "contact": "某人"}).json()["id"]
    other = {"X-Openid": "test-openid-other"}
    assert client.get("/api/addresses", headers=other).json()["items"] == []
    assert client.delete(f"/api/addresses/{aid}", headers=other).status_code == 404
    assert client.get("/api/addresses").status_code == 401
    assert client.delete(f"/api/addresses/{aid}").status_code == 401

def test_order_out_has_settled_at(client, db_connection):
    _clear(db_connection)
    # 下单→接单→结算后 GET /api/orders/{id}：settled_at 非空 iso；未结算单为 None
```

- [ ] **Step 2: 运行确认失败** — `pytest tests/test_addresses.py -v`，Expected: 404/ImportError
- [ ] **Step 3: 实现** — Address 模型（user_id FK、tag/text/contact String、created_at）；迁移 autogenerate 核对；schemas（strip 非空 + 长度约束 + settled_at serializer 同 created_at）；router（get-or-create user 复用 orders.py 的依赖模式；上限 10 检查；delete 归属 where 双条件）；_order_out 填 settled_at；main.py 挂载（无 admin 依赖，端点内 openid）
- [ ] **Step 4: 运行确认通过 + 全量回归** — Expected: 4 passed；`pytest` 全绿
- [ ] **Step 5: 提交** — `git commit -m "feat(addresses): address book CRUD + OrderOut.settled_at"`

### Task 2: 小程序"我的"页按原型实现

**Files:**
- Create: `miniprogram/utils/mine-view.js`（纯函数：buildSettleRecords(orders)、addressLine(addr)）
- Modify: `miniprogram/pages/mine/mine.{js,wxml,wxss,json}`
- Create: `miniprogram/scripts/test-mine-view.mjs`
- Modify: `miniprogram/scripts/check-structure.mjs`（如页面清单需登记）

**Interfaces:**
- Consumes: Task 1 的 addresses API、OrderOut.settled_at；`utils/order-view.js` 摘要/金额助手（复用不重复造）；`config.js` SITE
- Produces: `buildSettleRecords(orders) → [{date: "11月24日", summary, amountText, methodText}]`（仅 done+settled，按 settled_at 倒序）；`addressLine({tag,text,contact}) → "{text} · {contact}"`

- [ ] **Step 1: 写失败断言** `test-mine-view.mjs`（node 直接跑，范式同 test-order-view.mjs）

```javascript
// buildSettleRecords：done+settled 单 → {date:'12月3日', summary:'纸板 5.5kg', amountText:'4.00', methodText:'微信转账'}
//   无 settle_method → '现金' 兜底不得出现（settled_amount 存在必有 method，断言原样映射）
//   pending/cancelled/无 settled_amount 单被过滤；按 settled_at 倒序
// addressLine：{tag:'家',text:'某址',contact:'陈某 · 138'} → '某址 · 陈某 · 138'
```

- [ ] **Step 2: 运行确认失败** — `node miniprogram/scripts/test-mine-view.mjs`，Expected: 模块不存在
- [ ] **Step 3: 实现 mine-view.js + mine 页** — 严格对照原型 mineStyles：用户行（52px 圆头像"青"衬线绿、16px"微信用户"；无 phone 不渲染副标题——裁定 4）；地址管理节（节头+ N 条、addrRow tag 绿框 chip+text+contact 12px 灰、+ 新增地址 44px 描边按钮）；新增表单（tag/text/contact 三输入 + 保存/取消，行内展开不跳页）；行内删除（右上小 ×，wx.showModal 确认——裁定 3）；结算记录节（recRow 日期+摘要 / 衬线绿金额+方式）；关于节（营业时间/站点地址，SITE 常量）；onShow 拉取地址+订单（沿用 orders 页 request 封装与失败文案模式）
- [ ] **Step 4: 运行确认通过 + 结构检查** — `node miniprogram/scripts/test-mine-view.mjs && node miniprogram/scripts/check-structure.mjs`
- [ ] **Step 5: 提交** — `git commit -m "feat(mp): mine page per prototype — profile, address book, settle records, about"`

### Task 3: 下单页地址簿选择

**Files:**
- Modify: `miniprogram/pages/sell/sell.{js,wxml,wxss}`
- Modify: `miniprogram/utils/order-form.js`（如提交校验需感知选中地址）/ `miniprogram/scripts/test-order-form.mjs`

**Interfaces:**
- Consumes: Task 1 addresses API；Task 2 `addressLine`
- Produces: 上门单提交 address 为 `addressLine(选中)` 或手输文本

- [ ] **Step 1: 写失败断言**（test-order-form.mjs 追加或新 test-sell-address.mjs）
  - 有地址簿：payload address = "text · contact"（addressLine 格式）
  - 选中"其他地址"：payload = 手输 trim；空手输 → 校验错误（沿用"请填写上门地址"）
  - 空地址簿：行为与现状一致（手输必填）
- [ ] **Step 2: 运行确认失败** — Expected: 断言失败（现 payload 只有手输）
- [ ] **Step 3: 实现** — sell.js onLoad/onShow 拉地址簿；wxml 上门区块：有地址时渲染 radio 列表（原型 formStyles.addrRow：radio 圆点 scale 动画、tag chip、text、contact）+ 末项"其他地址（手输）"选中展开原 input；空簿保持现 input；提交逻辑按选中态取 addressLine 或手输——裁定 1/2
- [ ] **Step 4: 运行确认通过** — node 断言全绿
- [ ] **Step 5: 提交** — `git commit -m "feat(mp): sell page picks address from address book (manual fallback)"`

### Task 4: UI 证据 + 治理关闭 + 验收脚本 + CHANGELOG

**Files:**
- Create: `qa/mine/`（impl-mine.png、impl-sell-addr.png、proto-mine.png、proto-sell-addr.png、visual-qa.md、accessibility.md；托架脚本沿用 build-previews 模式）
- Modify: `scripts/verify-orders.sh`（地址簿回环：POST→GET→DELETE→404；settled_at grep）
- Modify: `CHANGELOG.md`（[0.6.0-mine-addresses]）

- [ ] **Step 1: 托架截图** — 真实 API + 真实 wxss 生成 mine 页与 sell 地址区预览（造 2 地址 + 1 结算单数据）；原型对应屏截图
- [ ] **Step 2: visual-qa.md + accessibility.md** — 逐区块对照表（用户行/地址管理/结算记录/关于/sell radio 列表）；有意差异点名（删除入口、手输兜底、无尾号行）
- [ ] **Step 3: 治理关闭** — `otw.py ui init --task-id mine-u1 --level U1` → record-evidence ×3 → `ui check --phase close`
- [ ] **Step 4: verify-orders.sh 扩展 + 全量跑** — 地址簿 CRUD 回环（中文 body 走文件、唯一标记防旧记录冒充、python stdin 显式 UTF-8——沿用 0.5.0 修复模式）；Expected: `ORDERS SLICE VERIFICATION PASSED`
- [ ] **Step 5: CHANGELOG + 提交** — [0.6.0-mine-addresses]；`git commit -m "chore: mine+addresses slice integration verified + changelog 0.6.0"`

## 收尾（executing-plans）

对抗审查（adversarial-review，codex ×3 镜头）→ 修复轮 → 账本 Final 行 → 清理工作区 → 最终汇报。
