// groupPrices 纯函数断言（node 直跑）
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { groupPrices } = require("../utils/group-prices.js");

const items = [
  { category_id: 1, category_name: "纸板", parent_name: "纸类", pricing_type: "weight", unit_price: "0.80", prev_price: "0.70", unit: "kg" },
  { category_id: 2, category_name: "报纸", parent_name: "纸类", pricing_type: "weight", unit_price: "1.00", prev_price: "1.00", unit: "kg" },
  { category_id: 3, category_name: "铜", parent_name: "金属", pricing_type: "weight", unit_price: "40.00", prev_price: "42.00", unit: "kg" },
  { category_id: 4, category_name: "旧空调", parent_name: null, pricing_type: "unit", unit_price: "150.00", prev_price: null, unit: "台" },
];

const groups = groupPrices(items);
assert.equal(groups.length, 3, "应分 3 组");
assert.equal(groups[0].parent_name, "纸类");
assert.equal(groups[0].items.length, 2);
assert.equal(groups[1].parent_name, "金属");
assert.equal(groups[2].parent_name, "其他", "null parent 归入其他");
assert.equal(groups[2].items[0].unit_price, "150.00", "价格字符串原样保留");

// 涨跌（原型：▲ 绿 / ▼ 墨灰，平与无昨日价不显示）
const paper = groups[0].items[0];
assert.equal(paper.chgText, "▲ 较昨日 +0.10");
assert.equal(paper.chgUp, true);
const newspaper = groups[0].items[1];
assert.equal(newspaper.chgText, "", "持平不显示涨跌");
const copper = groups[1].items[0];
assert.equal(copper.chgText, "▼ 较昨日 -2.00");
assert.equal(copper.chgUp, false);
const ac = groups[2].items[0];
assert.equal(ac.chgText, "", "无昨日价不显示涨跌");

// 刀3：首页价目价格统一两位小数（0.80 / 150.00），短涨跌供双列宫格
assert.equal(paper.priceText, "0.80");
assert.equal(ac.priceText, "150.00");
assert.equal(paper.chgShort, "▲0.10");
assert.equal(newspaper.chgShort, "平");
assert.equal(copper.chgShort, "▼2.00");
assert.equal(ac.chgShort, "", "无昨日价短涨跌留空");

assert.deepEqual(groupPrices([]), [], "空数组返回空");

console.log("OK: groupPrices 断言通过");
