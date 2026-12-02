// auth 纯函数断言（node 直跑，wx 用内存存储打桩）
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);

function makeWx() {
  const store = {};
  globalThis.wx = {
    getStorageSync: (k) => (k in store ? store[k] : ""),
    setStorageSync: (k, v) => {
      store[k] = v;
    },
  };
}

const { ensureLogin } = require("../utils/auth.js");

// 新装机：生成 mock-xxxxxxxx 并持久化
makeWx();
const id1 = ensureLogin();
assert.match(id1, /^mock-[a-z0-9]{8}$/, "生成固定格式身份");
assert.equal(wx.getStorageSync("openid"), id1, "生成后必须持久化");
assert.equal(ensureLogin(), id1, "同机二次调用返回同一身份");

// 另一台新装机：身份必须不同（不能共享订单历史）
makeWx();
const id2 = ensureLogin();
assert.notEqual(id2, id1, "不同装机身份必须不同");

console.log("OK auth: ensureLogin generates, persists, and isolates mock identity");
