// request.js 刀3契约：GET query 拼参 + mock 模式 401 中文说明与清 mock token（node 直跑）
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const config = require("../config.js");
const reqPath = require.resolve("../utils/request.js");

const store = {};
const calls = { reLaunch: [] };
globalThis.getCurrentPages = () => [];
globalThis.wx = {
  getStorageSync: (k) => (k in store ? store[k] : ""),
  setStorageSync: (k, v) => { store[k] = v; },
  removeStorageSync: (k) => { delete store[k]; },
  reLaunch: (opts) => { calls.reLaunch.push(opts.url); },
  request: (opts) => { globalThis.__lastWxOpts = opts; },
};

delete require.cache[reqPath];
const { request } = require(reqPath);
config.MOCK_LOGIN = true;

// 1. GET data 自动拼到 query（中文 encode，undefined/null 跳过）
const p1 = request({ url: "/api/orders/mine", data: { status: "ongoing", page: 2, page_size: 10, ignored: undefined } });
const u = globalThis.__lastWxOpts.url;
assert.ok(u.startsWith("http://localhost:8000/api/orders/mine?"), "GET 参数进 query: " + u);
assert.ok(u.includes("status=ongoing") && u.includes("page=2") && u.includes("page_size=10"), u);
assert.ok(!u.includes("ignored"), u);
globalThis.__lastWxOpts.success({ statusCode: 200, data: { items: [] } });
await p1;

// 2. mock 模式 401：清 mock token、reject 中文说明，不跳真实登录页（local mock 不是微信登录失效）
wx.setStorageSync("session_token", "mock-deadbeef");
wx.setStorageSync("openid", "mock-deadbeef");
const p2 = request({ url: "/api/addresses" });
globalThis.__lastWxOpts.success({ statusCode: 401, data: { detail: "mock 登录已关闭" } });
let rejected = null;
await p2.catch((err) => { rejected = err; });
assert.ok(rejected, "mock 401 必须 reject");
assert.strictEqual(rejected.statusCode, 401);
assert.match(rejected.message, /MOCK_LOGIN_ENABLED/);
assert.match(rejected.data.detail, /本地 Mock 身份与服务端 MOCK_LOGIN_ENABLED 不一致/);
assert.strictEqual(wx.getStorageSync("session_token"), "", "401 后清掉失效 mock token 以便 ensureLogin 重发");
assert.deepStrictEqual(calls.reLaunch, [], "mock 401 不 reLaunch 登录页");

// 3. mock 401 迟到保护：发请求后用户已换 token，则不清新 token
wx.setStorageSync("session_token", "mock-old1111");
const p3 = request({ url: "/api/addresses" });
wx.setStorageSync("session_token", "mock-new2222");
globalThis.__lastWxOpts.success({ statusCode: 401, data: {} });
await p3.catch(() => {});
assert.strictEqual(wx.getStorageSync("session_token"), "mock-new2222", "迟到 401 不得清新 token");

console.log("OK: request-extra 断言通过");
