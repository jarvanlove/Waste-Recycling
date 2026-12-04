// mine-view 纯函数断言：node 直接运行
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { buildSettleRecords, addressLine } = require("../utils/mine-view.js");

// addressLine：下单 payload 与展示共用（text · contact，与流水摘要 · 切分协同）
assert.strictEqual(
  addressLine({ tag: "家", text: "青山区 建设一路 128 号 3 栋 502", contact: "陈女士 · 13800003721" }),
  "青山区 建设一路 128 号 3 栋 502 · 陈女士 · 13800003721",
);

const ORDERS = [
  { // 已结算上门单
    status: "done", settled_amount: "9.60", settle_method: "cash",
    settled_at: "2026-12-03T15:00:00", created_at: "2026-12-02T10:00:00",
    items: [
      { category_name: "纸板", pricing_type: "weight", weight: "9.50", quantity: null },
      { category_name: "报纸", pricing_type: "weight", weight: "2.00", quantity: null },
    ],
  },
  { // 未结算（pending）——不进记录
    status: "pending", settled_amount: null, settle_method: null, settled_at: null,
    created_at: "2026-12-03T09:00:00",
    items: [{ category_name: "杂塑", pricing_type: "weight", weight: "1.00", quantity: null }],
  },
  { // 已取消——不进记录
    status: "cancelled", settled_amount: null, settle_method: null, settled_at: null,
    created_at: "2026-12-01T09:00:00", items: [],
  },
  { // 较早的已结算按件单——排在后面
    status: "done", settled_amount: "150.00", settle_method: "wechat_transfer",
    settled_at: "2026-11-28T11:00:00", created_at: "2026-11-28T08:00:00",
    items: [{ category_name: "旧空调", pricing_type: "unit", weight: null, quantity: 1 }],
  },
  { // 结算瞬间的混合快照：状态仍 accepted 但已带上结算字段——不进记录（计划要求 done）
    status: "accepted", settled_amount: "8.00", settle_method: "cash",
    settled_at: "2026-12-04T10:00:00", created_at: "2026-12-04T09:00:00",
    items: [{ category_name: "纸板", pricing_type: "weight", weight: "10.00", quantity: null }],
  },
];

const records = buildSettleRecords(ORDERS);
assert.strictEqual(records.length, 2, "只保留有结算记录的单");
assert.deepStrictEqual(records[0], {
  date: "12月3日",
  summary: "纸板 9.5kg、报纸 2kg",
  amountText: "9.60",
  methodText: "现金",
});
assert.deepStrictEqual(records[1], {
  date: "11月28日",
  summary: "旧空调 ×1",
  amountText: "150.00",
  methodText: "微信转账",
});

// 倒序防御：输入乱序也按 settled_at 倒序
const shuffled = buildSettleRecords([ORDERS[3], ORDERS[0]]);
assert.strictEqual(shuffled[0].date, "12月3日");

assert.deepStrictEqual(buildSettleRecords([]), []);
assert.deepStrictEqual(buildSettleRecords(null), []);

console.log("OK: mine-view 断言通过");
