// siteOf 回退/命中断言：node 直接运行
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const config = require("../config.js");
const { siteOf } = require("../utils/site.js");

// 未拉取（globalData.site 为 null/undefined）→ 回退本地常量
assert.strictEqual(siteOf({ site: null }), config.SITE);
assert.strictEqual(siteOf({}), config.SITE);
assert.strictEqual(siteOf(undefined), config.SITE);

// 已拉取 → 用服务端单例（含 phone 字段）
const remote = { name: "验收站", hours: "每天 9:00–18:00", addr: "测试路 1 号", phone: "13000000000" };
assert.strictEqual(siteOf({ site: remote }), remote);

console.log("OK: siteOf 断言通过");

// 一键拨号与导航（mock wx）
const { callSitePhone, navigateToSite } = require("../utils/site-actions.js");
const calls = [];
global.wx = {
  showToast: (o) => calls.push(["toast", o.title]),
  makePhoneCall: (o) => calls.push(["call", o.phoneNumber]),
  openLocation: (o) => calls.push(["open", o.latitude, o.longitude]),
  setClipboardData: (o) => calls.push(["clip", o.data]),
};
assert.strictEqual(callSitePhone("13812345678"), true);
assert.deepStrictEqual(calls.pop(), ["call", "13812345678"]);
assert.strictEqual(callSitePhone(""), false);
assert.deepStrictEqual(calls.pop()[0], "toast");
assert.strictEqual(navigateToSite({ name: "仓笑", addr: "青山区建设一路128号" }), "copied");
assert.deepStrictEqual(calls.pop(), ["clip", "仓笑 青山区建设一路128号"]);
assert.strictEqual(navigateToSite({ name: "仓笑", addr: "青山区建设一路128号", latitude: 30.6, longitude: 114.4 }), "map");
assert.strictEqual(calls.pop()[0], "open");
console.log("OK: site-actions 断言通过");
