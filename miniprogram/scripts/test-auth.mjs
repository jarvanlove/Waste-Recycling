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
    removeStorageSync: (k) => {
      delete store[k];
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

// 0.14.0 修复轮：0.13 老客户端只缓存过 openid（无 session_token 键）——升级后必须沿用，
// 否则老用户的订单/地址会「凭空消失」
makeWx();
wx.setStorageSync("openid", "mock-legacy01");
assert.equal(ensureLogin(), "mock-legacy01", "老缓存 openid 必须沿用了身份");
assert.equal(wx.getStorageSync("session_token"), "mock-legacy01", "沿用同时补齐凭证键");

// 反向：mock 模式下残留的真实签名凭证本地 mock 服务端验不了（空密钥 → 503），必须清掉重发
makeWx();
wx.setStorageSync("session_token", "v1.abc.def");
wx.setStorageSync("openid", "real-openid-x");
const id3 = ensureLogin();
assert.match(id3, /^mock-[a-z0-9]{8}$/, "残留签名凭证必须清掉并重新生成 mock 身份");
assert.notEqual(id3, "v1.abc.def");

console.log("OK auth: ensureLogin generates, persists, and isolates mock identity");
