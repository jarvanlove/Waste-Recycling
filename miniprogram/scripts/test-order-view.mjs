// 订单视图纯函数断言（node 直跑）
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { statusMeta, summaryLine, methodLine, groupByStatus, timeText, settleMethodText } = require("../utils/order-view.js");

// statusMeta 四态
assert.deepEqual(statusMeta("pending"), { label: "待接单", cls: "st-pending" });
assert.deepEqual(statusMeta("accepted"), { label: "已接单", cls: "st-accepted" });
assert.deepEqual(statusMeta("done"), { label: "已完成", cls: "st-done" });
assert.deepEqual(statusMeta("cancelled"), { label: "已取消", cls: "st-cancelled" });

// summaryLine：按重 "名称 估重kg"，按件 "名称 ×数量"，顿号相连（估重去尾零）
const order = {
  type: "pickup",
  time_slot: "今天下午 14:00–17:00",
  created_at: "2026-12-02T16:30:00",
  items: [
    { category_name: "纸板", pricing_type: "weight", weight: "12.50", quantity: null },
    { category_name: "旧空调", pricing_type: "unit", weight: null, quantity: 1 },
  ],
};
assert.equal(summaryLine(order), "纸板 12.5kg、旧空调 ×1");

// methodLine
assert.equal(methodLine(order, "青山回收站"), "上门收 · 今天下午 14:00–17:00");
assert.equal(methodLine({ type: "dropoff" }, "青山回收站"), "送到站 · 青山回收站");

// timeText：ISO → "12-02 16:30"
assert.equal(timeText("2026-12-02T16:30:00"), "12-02 16:30");

// groupByStatus：固定顺序 待接单→已接单→已完成→已取消，空组跳过
const groups = groupByStatus([
  { id: 1, status: "done" },
  { id: 2, status: "pending" },
  { id: 3, status: "pending" },
  { id: 4, status: "cancelled" },
]);
assert.deepEqual(groups.map((g) => g.status), ["pending", "done", "cancelled"]);
assert.equal(groups[0].label, "待接单");
assert.equal(groups[0].orders.length, 2);
assert.equal(groups[1].orders[0].id, 1);

assert.deepEqual(groupByStatus([]), []);

console.log("OK: order-view 断言通过");

// ---- amountView：有结算显示实付，否则预估 ----
const { amountView } = require("../utils/order-view.js");
assert.deepEqual(
  amountView({ total_estimated: "10.00", settled_amount: "9.60" }),
  { label: "实付", value: "9.60" }
);
assert.deepEqual(
  amountView({ total_estimated: "10.00", settled_amount: null }),
  { label: "预估", value: "10.00" }
);
assert.deepEqual(
  amountView({ total_estimated: "10.00" }),
  { label: "预估", value: "10.00" }
);
assert.equal(settleMethodText("wechat_transfer"), "微信转账");
assert.equal(settleMethodText("cash"), "现金");
assert.equal(settleMethodText(null), "");
