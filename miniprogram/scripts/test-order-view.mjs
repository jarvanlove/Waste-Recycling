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
assert.equal(methodLine(order, "仓笑"), "上门收 · 今天下午 14:00–17:00");
assert.equal(methodLine({ type: "dropoff" }, "仓笑"), "送到站 · 仓笑");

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

// ---- 刀 3（0.23.0）Golden m6/m7/m8 扩展：徽标、类型、真实时段/时间轴、核销码、单乘号单位 ----
const ov = require("../utils/order-view.js");
const {
  statusBadgeCls, typeLabel, bookingLine, detailHeroLine, summaryRich, qtyDetailText,
  phoneTail, vcodeList, buildTimeline, discountAmountText,
} = ov;

assert.strictEqual(statusBadgeCls("pending"), "badge badge-ochre");
assert.strictEqual(statusBadgeCls("accepted"), "badge badge-solid");
assert.strictEqual(statusBadgeCls("done"), "badge badge-p");
assert.strictEqual(statusBadgeCls("cancelled"), "badge badge-gray");
assert.strictEqual(typeLabel({ type: "pickup" }), "上门收");
assert.strictEqual(typeLabel({ type: "dropoff" }), "送到站");

const fixedNow = new Date(2026, 11, 23, 10, 0, 0);
const pk = {
  type: "pickup", status: "accepted", slot_date: "2026-12-23", time_slot: "14:00–17:00",
  created_at: "2026-12-23T09:48:00", accepted_at: "2026-12-23T09:51:00", done_at: null, cancelled_at: null,
  items: [
    { category_name: "纸板", pricing_type: "weight", weight: "12.50", unit: "kg", unit_price: "0.80", amount: "10.00" },
    { category_name: "旧空调", pricing_type: "unit", quantity: 1, unit: "台", unit_price: "150.00", amount: "150.00" },
  ],
};
assert.strictEqual(bookingLine(pk, fixedNow), "今天 14:00–17:00 上门");
assert.strictEqual(bookingLine({ ...pk, slot_date: "2026-12-24" }, fixedNow), "明天 14:00–17:00 上门");
assert.strictEqual(bookingLine({ type: "dropoff", status: "pending" }, fixedNow), "送到站 · 到站报核销码或手机尾号");
assert.strictEqual(detailHeroLine(pk, fixedNow), "预约今天 12月23日 14:00–17:00 上门");
assert.strictEqual(summaryRich(pk), "纸板 12.5kg、旧空调 × 1台");
assert.strictEqual(qtyDetailText(pk.items[0]), "12.5kg × ¥0.80/kg");
assert.strictEqual(qtyDetailText(pk.items[1]), "1台 × ¥150.00/台");
assert.ok(!qtyDetailText(pk.items[0]).includes("××") && qtyDetailText(pk.items[0]).split("×").length === 2, "qtyText 只允许一个乘号");

assert.strictEqual(phoneTail("13857128890"), "8890");
assert.strictEqual(phoneTail(""), "");
assert.deepStrictEqual(vcodeList("826419"), ["8", "2", "6", "4", "1", "9"]);
assert.deepStrictEqual(vcodeList("12"), [], "非 6 位不硬拼格");

const tl = buildTimeline(pk);
assert.deepStrictEqual(tl.map((s) => [s.label, s.done]), [["提交订单", true], ["站长已接单", true], ["上门称重结算", false]]);
assert.strictEqual(tl[1].time, "12-23 09:51", "已接单用真实 accepted_at 时间");
assert.ok(tl[2].time.includes("14:00–17:00"));

const doneOrder = { ...pk, status: "done", done_at: "2026-12-23T16:05:00", settled_amount: "16.00", gross_amount: "16.32", discount_amount: "0.32" };
const tlDone = buildTimeline(doneOrder);
assert.deepStrictEqual(tlDone.map((s) => s.done), [true, true, true]);
assert.strictEqual(tlDone[2].time, "12-23 16:05", "完成用真实 done_at");
assert.strictEqual(discountAmountText(doneOrder), "-¥0.32");
assert.strictEqual(discountAmountText(pk), "");

const cancelTl = buildTimeline({ type: "pickup", status: "cancelled", created_at: "2026-12-18T10:00:00", cancelled_at: "2026-12-18T11:20:00" });
assert.strictEqual(cancelTl[cancelTl.length - 1].label, "订单已取消");
assert.strictEqual(cancelTl[cancelTl.length - 1].time, "12-18 11:20", "取消用真实 cancelled_at");

console.log("OK: order-view 刀3扩展断言通过");
