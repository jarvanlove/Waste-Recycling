// 下单页预填链路页面级断言：Page/wx/request 桩，node 直接运行
// 覆盖（0.12.0）：预填按 category_id 落到正确行——同名双品类夹具不串；
// 旧版脏 storage（仅名字无 id）不消费不报错
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);

// --- wx / Page / getApp 桩 ---
const storage = {};
global.wx = {
  setStorageSync(key, value) { storage[key] = value; },
  getStorageSync(key) { return storage[key]; },
  removeStorageSync(key) { delete storage[key]; },
};
let pageConfig = null;
global.Page = (cfg) => { pageConfig = cfg; };

// --- request 桩（sell.js require 时解构 —— 必须先替换再加载）---
const reqPath = require.resolve("../utils/request.js");
const reqMod = require(reqPath);
let pending = [];
reqMod.request = (opts) => new Promise((resolve, reject) => {
  pending.push({ ...opts, resolve, reject });
});
require("../pages/sell/sell.js");

function makePage() {
  const page = Object.create(pageConfig);
  page.data = JSON.parse(JSON.stringify(pageConfig.data));
  page.setData = function (patch) {
    for (const [key, value] of Object.entries(patch)) {
      const parts = key.split(".");
      let obj = this.data;
      while (parts.length > 1) obj = obj[parts.shift()];
      obj[parts[0]] = value;
    }
  };
  return page;
}
const flush = () => new Promise((r) => setTimeout(r, 0));

// 同名双「纸板」夹具：id=1 价 0.80，id=99 价 9.99（API 层 422 约束造不出，仅夹具层）
const PRICE_BODY = {
  date: "2026-12-09",
  effective_date: "2026-12-09",
  items: [
    { category_id: 1, category_name: "纸板", parent_name: "纸类", pricing_type: "weight", unit_price: "0.80", prev_price: null, unit: "kg" },
    { category_id: 99, category_name: "纸板", parent_name: "纸类", pricing_type: "weight", unit_price: "9.99", prev_price: null, unit: "kg" },
  ],
};

function bootWithPrefill(prefill) {
  delete storage.sell_prefill;
  if (prefill) storage.sell_prefill = prefill;
  pending = [];
  const page = makePage();
  page.onLoad();
  page.loadPrices();
  page.loadAddresses();
  pending.find((p) => p.url === "/api/prices/today").resolve(PRICE_BODY);
  pending.find((p) => p.url === "/api/addresses").resolve({ items: [] });
  return page;
}

// --- 1. 预填按 id 落到同名正确行：_picked 键 99，id=1 行不受影响 ---
{
  const page = bootWithPrefill({ category_id: 99, category_name: "纸板", quantity: 2 });
  await flush();
  assert.deepStrictEqual(page._picked, { 99: "2" }, "预填按 category_id 键落 picked，不串到 id=1");
  assert.equal(page._priceMap[99].price, "9.99", "priceMap 按 id 键，同名不互踩");
  assert.equal(page._priceMap[99].category_name, "纸板", "meta 带名字供文案反查");
  const rows = page.data.groups[0].items;
  const row99 = rows.find((r) => r.category_id === 99);
  const row1 = rows.find((r) => r.category_id === 1);
  assert.equal(row99.on, true, "id=99 行勾选");
  assert.equal(row99.qty, "2", "id=99 行数量来自草稿");
  assert.equal(row1.on, false, "同名 id=1 行不受影响");
  assert.match(page.data.msg, /已按「问一问」草稿预填：纸板/, "msg 只报预填品类名");
  assert.equal(storage.sell_prefill, undefined, "消费后清 storage");
}

// --- 2. 旧版脏 storage（仅名字无 id）→ 不消费、不报错、storage 被清除（一次性钥匙）---
{
  const page = bootWithPrefill({ category_name: "纸板", quantity: 2 });
  await flush();
  assert.deepStrictEqual(page._picked || {}, {}, "无 id 脏草稿不预填");
  assert.equal(page.data.loadFailed, false, "不报错");
  assert.equal(storage.sell_prefill, undefined, "脏草稿随读取清除，防回滚复活误消费");
}

// --- 3. 预填 id 不在价目（价目已换）→ 静默丢弃 ---
{
  const page = bootWithPrefill({ category_id: 7, category_name: "旧空调", quantity: 1 });
  await flush();
  assert.deepStrictEqual(page._picked || {}, {}, "价目外 id 不预填");
  assert.equal(page.data.msg, "", "无预填提示");
}

// --- 4. 勾选/输入同样按 id 键（wxml data-id 链路）---
{
  const page = bootWithPrefill(null);
  await flush();
  page.onToggle({ currentTarget: { dataset: { id: 99 } } });
  assert.deepStrictEqual(page._picked, { 99: "" }, "onToggle 按 dataset.id");
  page.onQtyInput({ currentTarget: { dataset: { id: 99 } }, detail: { value: "3.5" } });
  assert.equal(page._picked[99], "3.5", "onQtyInput 按 dataset.id");
  const rows = page.data.groups[0].items;
  assert.equal(rows.find((r) => r.category_id === 99).sub, "约 ¥34.97", "9.99×3.5 小计按 id=99 价");
  assert.equal(rows.find((r) => r.category_id === 1).on, false, "同名 id=1 仍未选");
}

console.log("OK: sell-prefill 断言通过");
