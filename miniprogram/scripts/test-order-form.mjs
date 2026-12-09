// 下单页纯函数断言（node 直跑）——0.12.0 起全程 category_id 键，名字只作展示
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { togglePick, setQty, buildItems, estimatedTotal, topMovers, lineAmountText, validateForSubmit, applyPrefill } = require("../utils/order-form.js");

// togglePick：勾选/取消（键为 category_id，数字键与 wxml data-id dataset 强转行为一致）
let picked = {};
picked = togglePick(picked, 1);
assert.deepEqual(picked, { 1: "" });
picked = togglePick(picked, 1);
assert.deepEqual(picked, {});
assert.deepEqual(togglePick(picked, 1), { 1: "" }, "不得原地修改入参");

// setQty：只允许数字与小数点
picked = setQty({ 1: "" }, 1, "12.5");
assert.equal(picked[1], "12.5");
picked = setQty(picked, 1, "12.5a");
assert.equal(picked[1], "12.5", "非法字符拒绝");
picked = setQty(picked, 1, "1.2.3");
assert.equal(picked[1], "12.5", "多个小数点拒绝");

const PRICE_MAP = {
  1: { category_id: 1, category_name: "纸板", price: "0.80", unit: "kg", pricing_type: "weight" },
  2: { category_id: 2, category_name: "旧空调", price: "150.00", unit: "台", pricing_type: "unit" },
};

// buildItems：过滤 qty<=0，区分 weight/quantity
const items = buildItems({ 1: "12.5", 2: "1" }, PRICE_MAP);
assert.deepEqual(items, [
  { category_id: 1, weight: "12.5" },
  { category_id: 2, quantity: 1 },
]);
assert.deepEqual(buildItems({ 1: "", 2: "0" }, PRICE_MAP), [], "空与 0 不入选");
assert.deepEqual(buildItems({ 1: "abc" }, PRICE_MAP), [], "非数字不入选");

// estimatedTotal：两位小数字符串
assert.equal(estimatedTotal({ 1: "12.5", 2: "1" }, PRICE_MAP), "160.00");
assert.equal(estimatedTotal({}, PRICE_MAP), "0.00");

// 同名不串（核心）：两个同名「纸板」不同价不同 id，id 键互不误选
const SAME_NAME_MAP = {
  ...PRICE_MAP,
  99: { category_id: 99, category_name: "纸板", price: "9.99", unit: "kg", pricing_type: "weight" },
};
assert.deepEqual(
  buildItems({ 99: "1" }, SAME_NAME_MAP),
  [{ category_id: 99, weight: "1" }],
  "同名按 id 选，不串到 id=1 的 0.80 价",
);
assert.equal(
  estimatedTotal({ 1: "1", 99: "1" }, SAME_NAME_MAP),
  (0.8 + 9.99).toFixed(2),
  "同名两行并存各按各价，合计不互踩",
);
assert.equal(
  validateForSubmit({ 99: "" }, SAME_NAME_MAP),
  "请填写「纸板」的估重",
  "报错文案仍显示名字（来自 meta.category_name）",
);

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
assert.equal(lineAmountText("0.50", 0.01), "0.01", "0.50×0.01=0.005 → half-up 0.01");
const ROUND_MAP = {
  1: { category_id: 1, category_name: "纸板", price: "0.50", unit: "kg", pricing_type: "weight" },
  3: { category_id: 3, category_name: "报纸", price: "0.50", unit: "kg", pricing_type: "weight" },
};
assert.equal(
  estimatedTotal({ 1: "0.01", 3: "0.01" }, ROUND_MAP),
  "0.02",
  "合计 = 行级舍入后求和（与服务端一致），不是先加总再舍入"
);
assert.equal(estimatedTotal({ 1: "12.5", 2: "1" }, PRICE_MAP), "160.00", "常规金额不变");

// validateForSubmit：返回错误文案，空串为通过
assert.equal(validateForSubmit({ 2: "1.9" }, PRICE_MAP), "「旧空调」按件计价，数量需为整数");
assert.equal(validateForSubmit({ 2: "0.5" }, PRICE_MAP), "「旧空调」按件计价，数量需为整数");
assert.equal(validateForSubmit({ 1: "1.234" }, PRICE_MAP), "「纸板」估重最多两位小数");
assert.equal(validateForSubmit({ 1: "" }, PRICE_MAP), "请填写「纸板」的估重");
assert.equal(validateForSubmit({ 2: "0" }, PRICE_MAP), "请填写「旧空调」的数量");
assert.equal(validateForSubmit({ 1: "12.5", 2: "1" }, PRICE_MAP), "", "合法输入通过");

// applyPrefill：问一问草稿预填（storage 交接 → picked），0.12.0 起按 category_id 命中
const PREFILL = { category_id: 2, category_name: "旧空调", quantity: 2 };
assert.deepStrictEqual(
  applyPrefill({}, PREFILL, PRICE_MAP),
  { 2: "2" },
  "品类在价目 → picked 落数量字符串（id 键）",
);
assert.deepStrictEqual(
  applyPrefill({ 1: "3" }, PREFILL, PRICE_MAP),
  { 1: "3", 2: "2" },
  "保留已选，追加预填",
);
assert.deepStrictEqual(
  applyPrefill({ 1: "3" }, { ...PREFILL, category_id: 999 }, PRICE_MAP),
  { 1: "3" },
  "品类不在价目（价目已换）→ 不预填不报错",
);
assert.deepStrictEqual(
  applyPrefill({ 1: "3" }, { category_name: "旧空调", quantity: 2 }, PRICE_MAP),
  { 1: "3" },
  "旧版脏 storage（仅名无 id）→ 静默丢弃",
);
// 0.12.0 审查修复：畸形入参不得注入（继承属性键/数组强转/前缀解析）
assert.deepStrictEqual(
  applyPrefill({}, { category_id: "constructor", quantity: 2 }, PRICE_MAP),
  {},
  '"constructor" 继承属性不得命中目录',
);
assert.deepStrictEqual(
  applyPrefill({}, { category_id: [99], quantity: 2 }, Object.assign({}, PRICE_MAP, { 99: { category_id: 99, category_name: "纸板", price: "9.99", unit: "kg", pricing_type: "weight" } })),
  {},
  "数组 id 不得强转键选中真实行",
);
assert.deepStrictEqual(
  applyPrefill({ 2: "1" }, { category_id: 2, quantity: "2kg" }, PRICE_MAP),
  { 2: "1" },
  '"2kg" 不得靠 parseFloat 前缀混过按件校验',
);
assert.deepStrictEqual(
  applyPrefill({ 2: "1" }, { category_id: 2 }, PRICE_MAP),
  { 2: "1" },
  "缺 quantity 不预填",
);
assert.deepStrictEqual(
  applyPrefill({ 2: "1" }, { category_id: 2, quantity: 0 }, PRICE_MAP),
  { 2: "1" },
  "quantity 0 不预填",
);
assert.deepStrictEqual(applyPrefill({ 1: "3" }, null, PRICE_MAP), { 1: "3" });
