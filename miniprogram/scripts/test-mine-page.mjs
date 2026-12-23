// 我的页页面逻辑断言：Page/wx/request 桩，node 直接运行
// 覆盖：地址与结算记录独立加载（互不累赘）、旧响应不覆盖新响应、保存中不可取消
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);

// --- wx / Page 桩 ---
const reLaunches = [];
const memStore = {};
global.wx = {
  showModal(opts) { opts.success({ confirm: true }); },
  showToast() {},
  reLaunch(opts) { reLaunches.push(opts.url); },
  getStorageSync(k) { return memStore[k] || ""; },
  setStorageSync(k, v) { memStore[k] = v; },
  removeStorageSync(k) { delete memStore[k]; },
};
global.getApp = () => ({ globalData: { site: null } });
let pageConfig = null;
global.Page = (cfg) => { pageConfig = cfg; };

// --- request 桩：挂起队列，测试手动 resolve/reject ---
const reqPath = require.resolve("../utils/request.js");
const reqMod = require(reqPath);
let pending = [];
reqMod.request = (opts) => new Promise((resolve, reject) => {
  pending.push({ ...opts, resolve, reject });
});
// mine.js 在 require 时解构 request —— 必须先替换再加载
require("../pages/mine/mine.js");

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
const A1 = { id: 1, tag: "家", text: "建设一路 128 号", contact: "陈 138" };
const A2 = { id: 2, tag: "父母家", text: "和平大道 66 号", contact: "陈父 139" };

// --- 1. 地址与记录独立：订单接口 503 不拖累地址列表更新（站点信息请求同时发出，失败由 site.js 内部吞掉）---
{
  pending = [];
  const page = makePage();
  page.onShow();
  assert.strictEqual(pending.length, 5, "onShow 并发拉站点+资料+地址+订单+欠款");
  const siteReq = pending.find((p) => p.url === "/api/site");
  const profReq = pending.find((p) => p.url === "/api/user/profile");
  const addrReq = pending.find((p) => p.url === "/api/addresses");
  const orderReq = pending.find((p) => p.url === "/api/orders/mine");
  const creditReq = pending.find((p) => p.url === "/api/credits/mine");
  siteReq.reject({ statusCode: 503 }); // loadSite 内部回退本地常量，页面无感
  profReq.resolve({ nickname: "王女士", phone: "13857128890" });
  addrReq.resolve({ items: [A1] });
  orderReq.reject({ statusCode: 503 });
  creditReq.resolve({ balance: "36.50", records: [] });
  await flush();
  assert.deepStrictEqual(page.data.addresses, [A1], "订单失败不得阻止地址更新");
  assert.strictEqual(page.data.displayName, "王女士");
  assert.strictEqual(page.data.phoneText, "138 5712 8890", "手机号 3-4-4 分组显示");
  assert.strictEqual(page.data.avatarText, "王");
  assert.deepStrictEqual(page.data.site, require("../config.js").SITE, "站点请求失败回退本地常量");
  assert.strictEqual(page.data.loadFailed, false, "地址成功就不算页级失败");
  assert.strictEqual(page.data.recFailed, true, "记录区独立显示失败");
  assert.strictEqual(page.data.credit.balanceText, "¥36.50", "欠款接口成功展示余额");
  assert.strictEqual(page.data.credit.hasDebt, true);
}

// --- 2. 旧响应不得覆盖新响应（stale guard）---
{
  pending = [];
  const page = makePage();
  page.loadAddresses();
  page.loadAddresses();
  assert.strictEqual(pending.length, 2);
  pending[1].resolve({ items: [A2] }); // 后发先回（新）
  await flush();
  pending[0].resolve({ items: [A1] }); // 先发后回（旧）
  await flush();
  assert.deepStrictEqual(page.data.addresses, [A2], "旧响应不得覆盖新列表");
}

// --- 3. 保存中不可取消；保存成功只重拉地址 ---
{
  pending = [];
  const page = makePage();
  page.onAddOpen();
  page.setData({ "form.tag": "家", "form.text": "x 路 1 号", "form.contact_name": "王女士", "form.phone": "13857128890" });
  page.onAddSave();
  assert.strictEqual(page.data.saving, true);
  page.onAddCancel();
  assert.strictEqual(page.data.adding, true, "保存中取消必须无效");
  const post = pending.find((p) => p.method === "POST");
  post.resolve({ id: 3, tag: "家", text: "x 路 1 号", contact: "王 137" });
  await flush();
  assert.strictEqual(page.data.adding, false, "保存成功后收起表单");
  assert.strictEqual(page.data.msg, "已保存");
  assert.deepStrictEqual(post.data.contact_phone, undefined);
  assert.strictEqual(post.data.contact_name, "王女士");
  assert.strictEqual(post.data.phone, "13857128890");
  const reload = pending.filter((p) => p.url === "/api/addresses" && !p.method);
  assert.ok(reload.length >= 1, "保存成功后重拉地址列表");
  assert.ok(!pending.some((p) => p.url === "/api/orders/mine"), "保存地址不触发订单重拉");
}

// --- 4. 编辑地址走 PUT /api/addresses/{id}，手机号格式校验拦截 ---
{
  pending = [];
  const page = makePage();
  page.setData({
    addresses: [{ id: 9, tag: "家", text: "旧路 1 号", contact_name: "陈", phone: "13857128890", contact: "陈 13857128890" }],
  });
  page.onEditAddress({ currentTarget: { dataset: { id: 9 } } });
  assert.strictEqual(page.data.editingId, 9);
  assert.strictEqual(page.data.form.phone, "13857128890");
  page.onFormInput({ currentTarget: { dataset: { field: "phone" } }, detail: { value: "123" } });
  await page.onAddSave();
  assert.ok(!pending.some((p) => p.method === "PUT"), "手机号非法不发 PUT");
  assert.match(page.data.msg, /11 位/);
  page.setData({ "form.phone": "13912345678" });
  const pSave = page.onAddSave();
  const put = pending.find((p) => p.method === "PUT");
  assert.strictEqual(put.url, "/api/addresses/9");
  put.resolve({ id: 9 });
  await flush();
  pending.filter((r) => r.url === "/api/addresses" && !r.method).pop().resolve({ items: [] });
  await pSave;
  assert.strictEqual(page.data.editingId, null);
}

// --- 5. 资料保存 PUT /api/user/profile 与退出登录 ---
{
  pending = [];
  const page = makePage();
  page.onEditProfile();
  page.onProfileInput({ currentTarget: { dataset: { field: "nickname" } }, detail: { value: "李姐" } });
  page.onProfileInput({ currentTarget: { dataset: { field: "phone" } }, detail: { value: "13911112222" } });
  const pSave = page.onSaveProfile();
  const put = pending.find((p) => p.url === "/api/user/profile" && p.method === "PUT");
  put.resolve({ nickname: "李姐", phone: "13911112222" });
  await pSave;
  assert.strictEqual(page.data.displayName, "李姐");
  assert.strictEqual(page.data.avatarText, "李");
  assert.strictEqual(page.data.phoneText, "139 1111 2222");

  wx.removeStorageSync && wx.removeStorageSync("session_token");
  page.onLogout();
  assert.deepStrictEqual(reLaunches, ["/pages/login/login"], "退出登录后 reLaunch 登录页");
}

console.log("OK: mine-page 断言通过");
