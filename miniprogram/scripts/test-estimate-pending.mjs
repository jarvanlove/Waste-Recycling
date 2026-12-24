// 0.27.0 估重松绑：实物参照卡点选填入 + 「师傅看货」免估重下单 + 待称展示
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const storage = {};
let pageConfig = null;
globalThis.Page = (cfg) => { pageConfig = cfg; };
globalThis.wx = {
  getStorageSync: (k) => (k in storage ? storage[k] : ""),
  setStorageSync: (k, v) => { storage[k] = v; },
  removeStorageSync: (k) => { delete storage[k]; },
  pageScrollTo: () => {},
  showToast: () => {},
  setNavigationBarTitle: () => {},
  switchTab: () => {},
};

const reqMod = require("../utils/request.js");
const pending = [];
reqMod.request = (opts) => new Promise((resolve, reject) => pending.push({ ...opts, resolve, reject }));
require("../pages/sell/sell.js");

const { buildRefCards, buildItems, validateForSubmit } = require("../utils/order-form.js");
const { summaryRich, summaryLine, qtyDetailText } = require("../utils/order-view.js");

const PRICE_MAP = {
  1: { category_id: 1, category_name: "纸板", price: "0.80", unit: "kg", pricing_type: "weight" },
  3: { category_id: 3, category_name: "塑料瓶", price: "2.00", unit: "kg", pricing_type: "weight" },
  2: { category_id: 2, category_name: "旧空调", price: "150", unit: "台", pricing_type: "unit" },
};

// 1. 实物参照卡纯函数
const cards = buildRefCards(PRICE_MAP, {});
assert.equal(cards.length, 3);
assert.equal(cards[0].category_id, 1);
assert.equal(cards[0].qty, "12");
assert.equal(cards[2].qty, "1");

// 2. 免估重 buildItems / validateForSubmit
assert.deepStrictEqual(buildItems({ 1: "" }, PRICE_MAP, false), []);
assert.deepStrictEqual(buildItems({ 1: "" }, PRICE_MAP, true), [{ category_id: 1 }]);
assert.deepStrictEqual(
  buildItems({ 1: "5", 2: "2" }, PRICE_MAP, true),
  [{ category_id: 1, weight: "5" }, { category_id: 2, quantity: 2 }],
);
assert.equal(validateForSubmit({ 1: "" }, PRICE_MAP, true), "");
assert.equal(validateForSubmit({ 1: "" }, PRICE_MAP, false), "请填写「纸板」的估重");
assert.ok(validateForSubmit({ 2: "" }, PRICE_MAP, true).length > 0, "按件品类仍须填件数");

// 3. 订单展示 weight=null 不出现 null
const pendingOrder = {
  items: [
    { category_name: "纸板", pricing_type: "weight", weight: null, unit: "kg", unit_price: "0.80", amount: "0.00" },
    { category_name: "旧空调", pricing_type: "unit", quantity: 1, unit: "台", unit_price: "150", amount: "150" },
  ],
};
assert.ok(summaryRich(pendingOrder).includes("纸板 待称"), "summaryRich 显示待称");
assert.ok(!summaryLine(pendingOrder).includes("null"), "summaryLine 不含 null");
assert.equal(qtyDetailText(pendingOrder.items[0]), "待称");

// 4. 页面交互：参照卡点按 + 免估重开关 + 提交 payload
function makePage() {
  const page = Object.create(pageConfig);
  page.data = JSON.parse(JSON.stringify(pageConfig.data));
  page.setData = function (patch) { Object.assign(this.data, patch); };
  return page;
}
const flush = () => new Promise((r) => setTimeout(r, 0));

const page = makePage();
page.onLoad({ mode: "door" });
page.loadPrices();
pending.find((p) => p.url === "/api/prices/today").resolve({
  items: [
    { category_id: 1, category_name: "纸板", parent_name: "纸类", pricing_type: "weight", unit_price: "0.80", unit: "kg" },
    { category_id: 3, category_name: "塑料瓶", parent_name: "塑料", pricing_type: "weight", unit_price: "2.00", unit: "kg" },
    { category_id: 2, category_name: "旧空调", parent_name: "家电", pricing_type: "unit", unit_price: "150", unit: "台" },
  ],
});
await flush();
assert.equal(page.data.refCards.length, 3, "页面下发 3 张可点参照卡");

page.onRefTap({ currentTarget: { dataset: { id: 1, qty: "12" } } });
assert.equal(page._picked[1], "12", "点参照卡填入 12kg");
assert.equal(page.data.total, "9.60");

page.onToggle({ currentTarget: { dataset: { id: 1 } } });
assert.equal(Object.keys(page._picked).length, 0);

page.onToggle({ currentTarget: { dataset: { id: 3 } } });
page.onToggle({ currentTarget: { dataset: { id: 2 } } });
page.onQtyInput({ currentTarget: { dataset: { id: 2 } }, detail: { value: "1" } });
page.onNext();
assert.equal(page.data.step, 1, "未开免估重时缺塑料瓶估重被拦");

page.onToggleEstimatePending();
assert.equal(page.data.estimatePending, true);
page.onNext();
assert.equal(page.data.step, 2, "开启免估重后进入第 2 步");

page.setData({ address: "阳光花园 3 栋", contact_phone: "13857128890", timeSlot: "09:00–12:00", slotDate: "2099-01-01" });
const p = page.onSubmit();
const post = pending.filter((r) => r.url === "/api/orders").pop();
assert.equal(post.data.estimate_pending, true, "payload 带 estimate_pending");
const plastic = post.data.items.find((it) => it.category_id === 3);
assert.ok(plastic && plastic.weight === undefined, "未估重品类不带 weight 字段");
post.resolve({ id: 99 });
await p;
await flush();
assert.equal(page.data.estimatePending, false, "提交成功后复位免估重开关");

console.log("OK: estimate-pending 参照卡/免估重/待称展示断言通过");
