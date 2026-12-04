// 下单页地址簿选择纯函数断言：node 直接运行
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { resolveSubmitAddress, MANUAL_ADDRESS } = require("../utils/order-form.js");

const ADDRS = [
  { tag: "家", text: "青山区 建设一路 128 号 3 栋 502", contact: "陈女士 · 13800003721" },
  { tag: "父母家", text: "青山区 和平大道 66 号 1 栋 301", contact: "陈父 · 13900001234" },
];

// 有地址簿：选中项 → "text · contact"（addressLine 格式，与流水摘要 · 切分协同）
assert.deepStrictEqual(resolveSubmitAddress(ADDRS, 0, ""), {
  address: "青山区 建设一路 128 号 3 栋 502 · 陈女士 · 13800003721",
});
assert.deepStrictEqual(resolveSubmitAddress(ADDRS, 1, "ignored"), {
  address: "青山区 和平大道 66 号 1 栋 301 · 陈父 · 13900001234",
});

// 选中"其他地址（手输）"：payload = 手输 trim
assert.deepStrictEqual(resolveSubmitAddress(ADDRS, MANUAL_ADDRESS, "  青山区 另一条街 1 号 · 王先生 13700000000  "), {
  address: "青山区 另一条街 1 号 · 王先生 13700000000",
});

// 手输为空 → 校验错误（沿用现文案）
assert.deepStrictEqual(resolveSubmitAddress(ADDRS, MANUAL_ADDRESS, "   "), {
  error: "请填写上门地址（含联系人与电话）",
});

// 空地址簿：行为与现状一致（手输必填）
assert.deepStrictEqual(resolveSubmitAddress([], MANUAL_ADDRESS, " 青山区 x 号 · 李 136 "), {
  address: "青山区 x 号 · 李 136",
});
assert.deepStrictEqual(resolveSubmitAddress([], 0, ""), {
  error: "请填写上门地址（含联系人与电话）",
});
assert.deepStrictEqual(resolveSubmitAddress(null, 0, ""), {
  error: "请填写上门地址（含联系人与电话）",
});

// 越界选中（地址被删后残留索引）→ 落回手输校验，不崩溃不伪造
assert.deepStrictEqual(resolveSubmitAddress(ADDRS, 9, ""), {
  error: "请填写上门地址（含联系人与电话）",
});

console.log("OK: sell-address 断言通过");
