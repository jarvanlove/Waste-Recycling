// groupPrices 纯函数断言（node 直跑）
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { groupPrices } = require("../utils/group-prices.js");

const items = [
  { category_id: 1, category_name: "纸板", parent_name: "纸类", pricing_type: "weight", unit_price: "0.80", unit: "kg" },
  { category_id: 2, category_name: "报纸", parent_name: "纸类", pricing_type: "weight", unit_price: "1.00", unit: "kg" },
  { category_id: 3, category_name: "铜", parent_name: "金属", pricing_type: "weight", unit_price: "40.00", unit: "kg" },
  { category_id: 4, category_name: "旧空调", parent_name: null, pricing_type: "unit", unit_price: "150.00", unit: "台" },
];

const groups = groupPrices(items);
assert.equal(groups.length, 3, "应分 3 组");
assert.equal(groups[0].parent_name, "纸类");
assert.equal(groups[0].items.length, 2);
assert.equal(groups[1].parent_name, "金属");
assert.equal(groups[2].parent_name, "其他", "null parent 归入其他");
assert.equal(groups[2].items[0].unit_price, "150.00", "价格字符串原样保留");

assert.deepEqual(groupPrices([]), [], "空数组返回空");

console.log("OK: groupPrices 断言通过");
