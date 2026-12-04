// 下单页地址簿选择纯函数断言：node 直接运行
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { resolveSubmitAddress, reconcileAddrSel, MANUAL_ADDRESS } = require("../utils/order-form.js");

const ADDRS = [
  { id: 11, tag: "家", text: "青山区 建设一路 128 号 3 栋 502", contact: "陈女士 · 13800003721" },
  { id: 22, tag: "父母家", text: "青山区 和平大道 66 号 1 栋 301", contact: "陈父 · 13900001234" },
];

// ---- resolveSubmitAddress：按地址 id 选择（不是数组下标）----
assert.deepStrictEqual(resolveSubmitAddress(ADDRS, 11, ""), {
  address: "青山区 建设一路 128 号 3 栋 502 · 陈女士 · 13800003721",
});
assert.deepStrictEqual(resolveSubmitAddress(ADDRS, 22, "ignored"), {
  address: "青山区 和平大道 66 号 1 栋 301 · 陈父 · 13900001234",
});

// 选中"其他地址（手输）"：payload = 手输 trim
assert.deepStrictEqual(resolveSubmitAddress(ADDRS, MANUAL_ADDRESS, "  青山区 另一条街 1 号 · 王先生 13700000000  "), {
  address: "青山区 另一条街 1 号 · 王先生 13700000000",
});
assert.deepStrictEqual(resolveSubmitAddress(ADDRS, MANUAL_ADDRESS, "   "), {
  error: "请填写上门地址（含联系人与电话）",
});

// 空地址簿：行为与现状一致（手输必填）
assert.deepStrictEqual(resolveSubmitAddress([], MANUAL_ADDRESS, " 青山区 x 号 · 李 136 "), {
  address: "青山区 x 号 · 李 136",
});
assert.deepStrictEqual(resolveSubmitAddress([], null, ""), {
  error: "请填写上门地址（含联系人与电话）",
});
assert.deepStrictEqual(resolveSubmitAddress(null, null, ""), {
  error: "请填写上门地址（含联系人与电话）",
});

// 选中的地址已被删除（id 不在列表）→ 落回手输校验，绝不静默改投另一条地址
assert.deepStrictEqual(resolveSubmitAddress(ADDRS, 99, ""), {
  error: "请填写上门地址（含联系人与电话）",
});
assert.deepStrictEqual(resolveSubmitAddress(ADDRS, 99, " 备用地址 · 王 137 "), {
  address: "备用地址 · 王 137",
});

// ---- reconcileAddrSel：新地址簿到达时如何调和当前选择 ----
// 首次加载（prevSel=null）：无手输 → 默认簿首；有手输 → 保留手输（不抢用户已填内容）
assert.strictEqual(reconcileAddrSel(ADDRS, null, ""), 11);
assert.strictEqual(reconcileAddrSel(ADDRS, null, " 已手输地址 "), MANUAL_ADDRESS);
assert.strictEqual(reconcileAddrSel([], null, ""), MANUAL_ADDRESS);

// 已选簿内地址且仍存在 → 保持
assert.strictEqual(reconcileAddrSel(ADDRS, 22, ""), 22);

// 已选地址被删（[11,22] 删掉 11 后刷新只剩 [22]）→ 不静默改投 22，转手输要求重选
assert.strictEqual(reconcileAddrSel([ADDRS[1]], 11, ""), MANUAL_ADDRESS);

// 已选手输 → 粘住（即使用户还没输入内容，也是显式选择）
assert.strictEqual(reconcileAddrSel(ADDRS, MANUAL_ADDRESS, ""), MANUAL_ADDRESS);

// 手输框有内容时无论 prevSel 是什么都不抢（防御：先输后选簿的场景以显式 onAddrSelect 为准，
// 但刷新调和永不把有手输内容的用户拽回簿地址）
assert.strictEqual(reconcileAddrSel(ADDRS, null, " 半截输入"), MANUAL_ADDRESS);

console.log("OK: sell-address 断言通过");
