// 下单页纯函数断言（node 直跑）
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { togglePick, setQty, buildItems, estimatedTotal, topMovers } = require("../utils/order-form.js");

// togglePick：勾选/取消
let picked = {};
picked = togglePick(picked, "纸板");
assert.deepEqual(picked, { 纸板: "" });
picked = togglePick(picked, "纸板");
assert.deepEqual(picked, {});
assert.deepEqual(togglePick(picked, "纸板"), { 纸板: "" }, "不得原地修改入参");

// setQty：只允许数字与小数点
picked = setQty({ 纸板: "" }, "纸板", "12.5");
assert.equal(picked["纸板"], "12.5");
picked = setQty(picked, "纸板", "12.5a");
assert.equal(picked["纸板"], "12.5", "非法字符拒绝");
picked = setQty(picked, "纸板", "1.2.3");
assert.equal(picked["纸板"], "12.5", "多个小数点拒绝");

const PRICE_MAP = {
  纸板: { category_id: 1, price: "0.80", unit: "kg", pricing_type: "weight" },
  旧空调: { category_id: 2, price: "150.00", unit: "台", pricing_type: "unit" },
};

// buildItems：过滤 qty<=0，区分 weight/quantity
const items = buildItems({ 纸板: "12.5", 旧空调: "1" }, PRICE_MAP);
assert.deepEqual(items, [
  { category_id: 1, weight: "12.5" },
  { category_id: 2, quantity: 1 },
]);
assert.deepEqual(buildItems({ 纸板: "", 旧空调: "0" }, PRICE_MAP), [], "空与 0 不入选");
assert.deepEqual(buildItems({ 纸板: "abc" }, PRICE_MAP), [], "非数字不入选");

// estimatedTotal：两位小数字符串
assert.equal(estimatedTotal({ 纸板: "12.5", 旧空调: "1" }, PRICE_MAP), "160.00");
assert.equal(estimatedTotal({}, PRICE_MAP), "0.00");

// topMovers：最大涨幅与最大跌幅各一条；无涨跌返回空
const priceItems = [
  { category_name: "纸板", unit_price: "0.90", prev_price: "0.80" },
  { category_name: "杂塑", unit_price: "0.75", prev_price: "0.80" },
  { category_name: "报纸", unit_price: "1.00", prev_price: "1.00" },
];
const movers = topMovers(priceItems);
assert.equal(movers.length, 2);
assert.equal(movers[0].category_name, "纸板");
assert.equal(movers[0].chgText, "▲ 较昨日 +0.10");
assert.equal(movers[0].chgUp, true);
assert.equal(movers[1].category_name, "杂塑");
assert.equal(movers[1].chgText, "▼ 较昨日 -0.05");
assert.equal(movers[1].chgUp, false);
assert.deepEqual(topMovers([{ category_name: "报纸", unit_price: "1.00", prev_price: "1.00" }]), [], "全平无速览");

console.log("OK: order-form 断言通过");

// ---- 行级舍入与提交校验（与服务端 half-up 行级舍入一致）----
const { lineAmountText, validateForSubmit } = require("../utils/order-form.js");

assert.equal(lineAmountText("0.50", 0.01), "0.01", "0.50×0.01=0.005 → half-up 0.01");
const ROUND_MAP = {
  纸板: { category_id: 1, price: "0.50", unit: "kg", pricing_type: "weight" },
  报纸: { category_id: 3, price: "0.50", unit: "kg", pricing_type: "weight" },
};
assert.equal(
  estimatedTotal({ 纸板: "0.01", 报纸: "0.01" }, ROUND_MAP),
  "0.02",
  "合计 = 行级舍入后求和（与服务端一致），不是先加总再舍入"
);
assert.equal(estimatedTotal({ 纸板: "12.5", 旧空调: "1" }, PRICE_MAP), "160.00", "常规金额不变");

// validateForSubmit：返回错误文案，空串为通过
assert.equal(validateForSubmit({ 旧空调: "1.9" }, PRICE_MAP), "「旧空调」按件计价，数量需为整数");
assert.equal(validateForSubmit({ 旧空调: "0.5" }, PRICE_MAP), "「旧空调」按件计价，数量需为整数");
assert.equal(validateForSubmit({ 纸板: "1.234" }, PRICE_MAP), "「纸板」估重最多两位小数");
assert.equal(validateForSubmit({ 纸板: "" }, PRICE_MAP), "请填写「纸板」的估重");
assert.equal(validateForSubmit({ 旧空调: "0" }, PRICE_MAP), "请填写「旧空调」的数量");
assert.equal(validateForSubmit({ 纸板: "12.5", 旧空调: "1" }, PRICE_MAP), "", "合法输入通过");

// applyPrefill：问一问草稿预填（storage 交接 → picked）
const { applyPrefill } = require("../utils/order-form.js");
const PREFILL = { category_id: 7, category_name: "旧空调", quantity: 2 };
assert.deepStrictEqual(
  applyPrefill({}, PREFILL, PRICE_MAP),
  { 旧空调: "2" },
  "品类在价目 → picked 落数量字符串",
);
assert.deepStrictEqual(
  applyPrefill({ 纸板: "3" }, PREFILL, PRICE_MAP),
  { 纸板: "3", 旧空调: "2" },
  "保留已选，追加预填",
);
assert.deepStrictEqual(
  applyPrefill({ 纸板: "3" }, { ...PREFILL, category_name: "已下架品类" }, PRICE_MAP),
  { 纸板: "3" },
  "品类不在价目（价目已换）→ 不预填不报错",
);
assert.deepStrictEqual(applyPrefill({ 纸板: "3" }, null, PRICE_MAP), { 纸板: "3" });
