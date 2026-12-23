// 真实微信登录链路断言（0.13.0 登录 + 0.14.0 会话凭证，node 直跑，wx 全桩）
// 覆盖：loginWithWechat 成功落双键（session_token 凭证 + openid 锚）/ 失败透传 detail /
//       异常成功体 reject（F11，含缺 token 旧形态）/ 登录页 onLoad 与 onLogin 分流 /
//       mock→real 切换清 mock- 残留（F12）/ request 迟到 401 不清新凭证（F8）
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);

const store = {};
const calls = { login: 0, request: 0, reLaunch: 0, toast: 0 };
let loginResult = { code: "wx-code-1" };
let requestResult = { statusCode: 200, data: { openid: "real-openid-9", token: "tok-9", expires_in: 604800 } };

globalThis.getCurrentPages = () => [];
globalThis.wx = {
  getStorageSync: (k) => (k in store ? store[k] : ""),
  setStorageSync: (k, v) => {
    store[k] = v;
  },
  removeStorageSync: (k) => {
    delete store[k];
  },
  login: (opts) => {
    calls.login += 1;
    if (loginResult instanceof Error) opts.fail(loginResult);
    else opts.success(loginResult);
  },
  request: (opts) => {
    calls.request += 1;
    if (requestResult instanceof Error) opts.fail(requestResult);
    else opts.success(requestResult);
  },
  reLaunch: (opts) => {
    calls.reLaunch += 1;
    calls.reLaunchUrl = opts.url;
  },
  showToast: (opts) => {
    calls.toast += 1;
    calls.toastTitle = opts.title;
  },
  getCurrentPages: () => [],
};

const { ensureLogin, loginWithWechat, clearLogin, isMock, cachedIdentity } = require("../utils/auth.js");
const config = require("../config.js");

// config.MOCK_LOGIN 为 true（开发默认）：isMock 真，ensureLogin 走 mock 分支（既有语义不破）
assert.equal(isMock(), true, "config.MOCK_LOGIN=true 时 isMock() 必须为 true");
const mockId = ensureLogin();
assert.match(mockId, /^mock-/, "MOCK 模式 ensureLogin 仍返回 mock 身份");

// 真登录：wx.login → POST /api/auth/login → 存 openid
clearLogin();
const openid = await loginWithWechat();
assert.equal(openid, "real-openid-9", "登录成功返回服务端 openid");
assert.equal(wx.getStorageSync("session_token"), "tok-9", "0.14.0：登录成功必须落 session_token 凭证");
assert.equal(wx.getStorageSync("openid"), "real-openid-9", "openid 展示锚同步落 storage");
assert.equal(calls.login, 1);
assert.equal(calls.request, 1);

// 失败：服务端 422 detail 必须透传，且不得写 storage
clearLogin();
requestResult = { statusCode: 422, data: { detail: "登录凭证无效或已过期（invalid code），请重试" } };
await assert.rejects(
  () => loginWithWechat(),
  /登录凭证无效/,
  "服务端 detail 必须透传到错误消息",
);
assert.equal(wx.getStorageSync("session_token"), "", "失败时不得写凭证");
assert.equal(wx.getStorageSync("openid"), "", "失败时不得写 openid");

// 失败：wx.request 网络错
requestResult = new Error("network down");
await assert.rejects(() => loginWithWechat(), /network down/);

// clearLogin 清理身份
wx.setStorageSync("openid", "x");
wx.setStorageSync("session_token", "y");
clearLogin();
assert.equal(wx.getStorageSync("session_token"), "", "clearLogin 必须清凭证");
assert.equal(wx.getStorageSync("openid"), "", "clearLogin 必须清 openid");

// 登录页：onLoad 已有身份 → 直接回首页；onLogin 成功 → reLaunch 首页
requestResult = { statusCode: 200, data: { openid: "real-openid-9", token: "tok-9" } };
let pageConfig = null;
globalThis.Page = (cfg) => {
  pageConfig = cfg;
};
globalThis.getApp = () => ({ globalData: { site: null } });
require("../pages/login/login.js");
assert.ok(pageConfig, "login.js 必须注册 Page");
const page = Object.create({ ...pageConfig, setData(d) { Object.assign(this.data, d); } });
config.MOCK_LOGIN = false;
page.data = { loading: false, loginError: "" };

calls.reLaunch = 0;
wx.setStorageSync("session_token", "already-in");
page.onLoad();
assert.equal(calls.reLaunch, 1, "已有身份进登录页必须直接回首页");
assert.equal(calls.reLaunchUrl, "/pages/home/home");
clearLogin();

calls.reLaunch = 0;
await page.onLogin();
assert.equal(wx.getStorageSync("session_token"), "tok-9", "onLogin 成功后凭证落 storage");
assert.equal(wx.getStorageSync("openid"), "real-openid-9", "onLogin 成功后 openid 落 storage");
assert.equal(calls.reLaunch, 1, "onLogin 成功后必须 reLaunch 首页");
assert.equal(page.data.loading, false, "登录结束 loading 必须复位");

// onLogin 失败：常驻错误卡 loginError 透出 detail，不用一闪 toast，不跳页（0.23.0 Golden m10）
clearLogin();
calls.reLaunch = 0;
calls.toast = 0;
requestResult = { statusCode: 503, data: { detail: "服务端未配置微信凭据" } };
await page.onLogin();
assert.equal(calls.toast, 0, "失败不再用一闪 toast");
assert.match(page.data.loginError, /凭据/);
assert.equal(page.data.loading, false, "失败后 loading 复位");
assert.equal(calls.reLaunch, 0, "失败不得跳页");
assert.equal(wx.getStorageSync("openid"), "", "失败不得写 storage");
// 再次登录成功：清掉旧错误卡
requestResult = { statusCode: 200, data: { openid: "real-openid-9", token: "tok-9" } };
await page.onLogin();
assert.equal(page.data.loginError, "", "重新登录成功必须清空错误卡");
assert.equal(calls.reLaunch, 1, "重登成功回首页");
clearLogin();
calls.reLaunch = 0;
// mock 模式退出后重进：点登录生成 mock 身份回首页
config.MOCK_LOGIN = true;
await page.onLogin();
assert.match(wx.getStorageSync("session_token"), /^mock-/, "mock 模式点登录恢复 mock 身份");
assert.equal(calls.reLaunch, 1, "mock 模式登录后回首页");
config.MOCK_LOGIN = false;
clearLogin();

// F11：HTTP 200 但 body 为 null/缺 openid → reject（否则 Promise 挂死，页面卡在「登录中」）
requestResult = { statusCode: 200, data: null };
await assert.rejects(() => loginWithWechat(), /登录响应异常/, "异常成功体必须 reject");
assert.equal(wx.getStorageSync("session_token"), "", "异常成功体不得写凭证");
assert.equal(wx.getStorageSync("openid"), "", "异常成功体不得写 openid");
// 0.14.0：有 openid 但缺 token 同样 reject（旧服务端回执形态不得当成功）
requestResult = { statusCode: 200, data: { openid: "real-openid-9" } };
await assert.rejects(() => loginWithWechat(), /登录响应异常/, "缺 token 的旧形态回执必须拒绝");

// F12：mock→real 切换，cachedIdentity 必须清掉 mock- 残留身份（app.js 与登录页共用同一判断）
config.MOCK_LOGIN = false;
wx.setStorageSync("session_token", "mock-abcdefgh");
wx.setStorageSync("openid", "mock-abcdefgh"); // 双键同播：只播单键会让「双键同清」断言空转
assert.equal(cachedIdentity(), "", "真实模式下 mock- 凭证不得沿用");
assert.equal(wx.getStorageSync("session_token"), "", "mock- 凭证残留必须已移除");
assert.equal(wx.getStorageSync("openid"), "", "双键同清");
calls.reLaunch = 0;
page.onLoad();
assert.equal(calls.reLaunch, 0, "登录页 onLoad 遇 mock- 残留不得视作已登录跳走");

// F8：request 401 迟到保护——旧请求（身份 A）的 401 不得清掉刚登录的新身份 B、不得跳登录页
const { request } = require("../utils/request.js");
const origRequest = wx.request;
let queue = [];
wx.request = (opts) => {
  queue.push(opts);
};
wx.setStorageSync("session_token", "token-A");
wx.setStorageSync("openid", "openid-A");
const late401 = request({ url: "/api/orders/mine" });
// 0.14.0 修复轮：必须实际以 Authorization: Bearer 头发出（凭证只走这一个头）
assert.equal(queue[0].header.Authorization, "Bearer token-A", "请求必须带 Bearer 凭证头");
wx.setStorageSync("session_token", "token-B"); // 期间用户已重新登录拿到新凭证
wx.setStorageSync("openid", "openid-B");
queue.shift().success({ statusCode: 401, data: { detail: "mock 登录已关闭" } });
await assert.rejects(late401);
assert.equal(wx.getStorageSync("session_token"), "token-B", "迟到 401 不得清掉新凭证");
assert.equal(wx.getStorageSync("openid"), "openid-B", "迟到 401 不得清掉新 openid 锚");
assert.equal(calls.reLaunch, 0, "迟到 401 不得跳登录页");

// 同会话 401（身份未变）仍须清身份并按现状跳登录页
wx.setStorageSync("session_token", "token-A");
wx.setStorageSync("openid", "openid-A");
queue = [];
const own401 = request({ url: "/api/orders/mine" });
queue.shift().success({ statusCode: 401, data: {} });
await assert.rejects(own401);
assert.equal(wx.getStorageSync("session_token"), "", "同会话 401 必须清凭证");
assert.equal(wx.getStorageSync("openid"), "", "同会话 401 必须双键同清");
assert.equal(calls.reLaunch, 1, "同会话 401 仍须跳登录页");
wx.request = origRequest;
config.MOCK_LOGIN = true;

console.log("OK login: real wechat login chain, page redirect, and failure paths");
