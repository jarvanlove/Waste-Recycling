// 0.25.0 刀5：订阅通知授权封装、欠款纯函数与订单详情「开启提醒」按钮断言
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { getTemplateIds, requestSubscribe } = require("../utils/notify.js");
const { buildCreditView } = require("../utils/credit-view.js");
const { settleMethodText } = require("../utils/order-view.js");

// 1. 模板 ID 读取：只收非空字符串并去重，模板未配置不弹授权框
assert.deepStrictEqual(getTemplateIds({}), []);
assert.deepStrictEqual(
  getTemplateIds({ wechat_tpl_accept: "T1", wechat_tpl_reslot: "  ", wechat_tpl_done: "T1" }),
  ["T1"],
);
let wxCalls = 0;
const wxEmpty = { requestSubscribeMessage() { wxCalls += 1; } };
const r0 = await requestSubscribe({ site: {}, wxObj: wxEmpty });
assert.deepStrictEqual(r0, { subscribed: 0, reason: "unavailable" });
assert.strictEqual(wxCalls, 0, "未配置模板时绝不调用 wx.requestSubscribeMessage");

// 2. 授权 accept 后上报 POST /api/notify/subscribe {results}
const posts = [];
const wxAccept = {
  requestSubscribeMessage(opts) {
    assert.deepStrictEqual(opts.tmplIds, ["T1", "T2"]);
    opts.success({ T1: "accept", T2: "reject" });
  },
};
const r1 = await requestSubscribe({
  site: { wechat_tpl_accept: "T1", wechat_tpl_done: "T2" },
  wxObj: wxAccept,
  requestFn: (o) => { posts.push(o); return Promise.resolve({ ok: true }); },
});
assert.strictEqual(r1.subscribed, 1);
assert.strictEqual(posts.length, 1);
assert.strictEqual(posts[0].url, "/api/notify/subscribe");
assert.strictEqual(posts[0].method, "POST");
assert.deepStrictEqual(posts[0].data.results, { T1: "accept", T2: "reject" });

// 3. 全部拒绝时不发上报请求，也不抛错
const wxReject = { requestSubscribeMessage(opts) { opts.success({ T1: "reject" }); } };
const r2 = await requestSubscribe({
  site: { wechat_tpl_accept: "T1" }, wxObj: wxReject,
  requestFn: () => { throw new Error("should not report"); },
});
assert.deepStrictEqual(r2, { subscribed: 0, reason: "declined" });

// 4. 欠款视图纯函数：纯流水映射、倒序明细、金额格式化、正余额提示线下结清
const cv = buildCreditView({
  balance: "28.00",
  records: [
    { id: 1, kind: "debit", amount: "36.50", balance_after: "36.50", memo: "称重赊账", created_at: "2026-12-23T10:00:00" },
    { id: 2, kind: "credit", amount: "8.50", balance_after: "28.00", memo: "微信还款", created_at: "2026-12-23T11:00:00" },
  ],
});
assert.strictEqual(cv.balanceText, "¥28.00");
assert.strictEqual(cv.hasDebt, true);
assert.strictEqual(cv.records.length, 2);
assert.strictEqual(cv.records[0].kindLabel, "还款销账");
assert.strictEqual(cv.records[0].amountText, "-¥8.50");
assert.strictEqual(cv.records[1].kindLabel, "赊账挂账");
assert.strictEqual(buildCreditView({ balance: "0", records: [] }).hasDebt, false);
assert.strictEqual(settleMethodText("credit"), "赊账挂账");

// 5. 订单详情页「开启提醒」：仅站点下发模板时展示，点击后调用授权并 toast 反馈
let pageCfg = null;
global.Page = (cfg) => { pageCfg = cfg; };
const toasts = [];
global.wx = {
  showToast: (o) => toasts.push(o.title),
  requestSubscribeMessage: (o) => o.success({ [o.tmplIds[0]]: "accept" }),
  getStorageSync: () => "mock-token",
  setStorageSync() {}, removeStorageSync() {},
};
const reqMod = require("../utils/request.js");
const origReq = reqMod.request;
reqMod.request = (opts) => opts.url === "/api/notify/subscribe"
  ? Promise.resolve({ ok: true })
  : Promise.resolve({});
global.getApp = () => ({ globalData: { site: { wechat_tpl_accept: "TPL_ACC" } } });
require("../pages/order-detail/order-detail.js");
reqMod.request = origReq;

const page = Object.create(pageCfg);
page.data = JSON.parse(JSON.stringify(pageCfg.data));
page.setData = (patch) => { Object.assign(page.data, patch); };
page._site = { wechat_tpl_accept: "TPL_ACC" };
assert.strictEqual(getTemplateIds(page._site).length, 1);
await page.onEnableNotify();
assert.strictEqual(page.data.subscribing, false);
assert.strictEqual(toasts[toasts.length - 1], "已开启微信提醒");

// 未配置模板时点按钮给出明确提示而不弹窗
toasts.length = 0;
page._site = {};
await page.onEnableNotify();
assert.strictEqual(toasts[toasts.length - 1], "站点暂未开通通知提醒");

console.log("test-credit-notify: all assertions passed");
