// 电子结算单图片纯布局与 canvas 绘制指令断言（node 桩直跑）
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { buildReceiptModel, layoutReceipt, drawReceiptOps, RECEIPT_WIDTH } = require("../utils/receipt-image.js");

const order = {
  order_no: "R20261223-0008",
  status: "done",
  verify_code: "826419",
  gross_amount: "16.32",
  discount_amount: "0.32",
  settled_amount: "16.00",
  settle_method: "wechat_transfer",
  settled_at: "2026-12-22T16:05:00",
  items: [
    { category_name: "纸板", pricing_type: "weight", weight: "12.40", unit: "kg", unit_price: "0.80", amount: "9.92" },
    { category_name: "塑料瓶", pricing_type: "weight", weight: "3.20", unit: "kg", unit_price: "2.00", amount: "6.40" },
  ],
};
const site = { name: "仓笑", addr: "青山区建设一路128号", phone: "13812345678" };

const model = buildReceiptModel(order, site);
assert.strictEqual(model.title, "仓 笑");
assert.ok(model.subtitle.includes("R20261223-0008"));
assert.deepStrictEqual(model.rows.map((r) => r.amount), ["9.92", "6.40"]);
assert.strictEqual(model.grossText, "¥16.32");
assert.strictEqual(model.discountText, "-¥0.32");
assert.strictEqual(model.settledText, "¥16.00");
assert.strictEqual(model.methodText, "微信转账");
assert.ok(model.timeText.startsWith("2026-12-22 16:05"));
assert.ok(model.footerLines.some((l) => l.includes("13812345678")));

const layout = layoutReceipt(model);
assert.strictEqual(layout.width, RECEIPT_WIDTH);
assert.strictEqual(RECEIPT_WIDTH, 750);
assert.ok(layout.height > 600 && layout.height < 2000, "画布高度随明细行自适应: " + layout.height);
const texts = layout.ops.filter((o) => o.type === "text").map((o) => o.text);
assert.ok(texts.some((t) => t.includes("仓 笑")));
assert.ok(texts.includes("-¥0.32"), "抹零必须在结算单图上留痕");
assert.ok(texts.includes("¥16.00"));

// 明细很多时画布继续加高不重叠（底部 footer y 递增）
const bigModel = buildReceiptModel({ ...order, items: Array.from({ length: 20 }, () => order.items[0]) }, site);
const bigLayout = layoutReceipt(bigModel);
assert.ok(bigLayout.height > layout.height, "20 行明细高度大于 2 行明细");
const ys = layout.ops.filter((o) => o.type === "text").map((o) => o.y);
assert.deepStrictEqual(ys, [...ys].sort((a, b) => a - b), "所有文本 y 坐标自上而下递增不重叠");

// drawReceiptOps 用桩 ctx 执行不抛错且画出文字
const drawn = [];
const ctx = { fillStyle: "", strokeStyle: "", font: "", textAlign: "", fillRect() {}, beginPath() {}, moveTo() {}, lineTo() {}, stroke() {}, fillText(t) { drawn.push(t); } };
drawReceiptOps(ctx, layout);
assert.ok(drawn.includes("仓 笑") && drawn.length === texts.length);

console.log("OK: receipt-image 断言通过");
