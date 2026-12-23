// 0.23.0 订单列表（m6：状态 tab/已取消保留/分页）与详情（m7/m8：核销码/尾号/时间轴/抹零/结算单预览）断言
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
let pageConfig = null;
globalThis.Page = (cfg) => { pageConfig = cfg; };
let modalConfirm = true;
const calls = { navTo: [], switchTab: [], toast: [], modal: 0, clipboard: [] };
globalThis.wx = {
  navigateTo: (o) => calls.navTo.push(o.url),
  switchTab: (o) => calls.switchTab.push(o.url),
  showToast: (o) => calls.toast.push(o.title),
  showModal: (o) => { calls.modal += 1; o.success({ confirm: modalConfirm }); },
  setClipboardData: (o) => { calls.clipboard.push(o.data); o.success(); },
};

const reqMod = require("../utils/request.js");
let pending = [];
reqMod.request = (opts) => new Promise((resolve, reject) => pending.push({ ...opts, resolve, reject }));
require("../pages/orders/orders.js");
const ordersCfg = pageConfig;
require("../pages/order-detail/order-detail.js");
const detailCfg = pageConfig;

function makePage(cfg) {
  const p = Object.create(cfg);
  p.data = JSON.parse(JSON.stringify(cfg.data));
  p.setData = function (patch) { Object.assign(this.data, patch); };
  return p;
}
const flush = () => new Promise((r) => setTimeout(r, 0));

const ORDERS = [
  {
    id: 11, order_no: "CX20261223008", type: "pickup", status: "accepted",
    time_slot: "14:00–17:00", slot_date: "2099-12-23", address: "阳光花园 3 栋 502",
    created_at: "2026-12-23T09:48:00", accepted_at: "2026-12-23T09:51:00",
    total_estimated: "16.00", settled_amount: null, verify_code: "826419", contact_phone: "13857128890",
    remark: "纸箱已捆好", discount_amount: null,
    items: [
      { category_name: "纸板", pricing_type: "weight", weight: "12.50", quantity: null, unit_price: "0.80", amount: "10.00", unit: "kg" },
      { category_name: "塑料瓶", pricing_type: "weight", weight: "3.00", quantity: null, unit_price: "2.00", amount: "6.00", unit: "kg" },
    ],
  },
  {
    id: 12, order_no: "CX20261223009", type: "dropoff", status: "cancelled",
    time_slot: null, created_at: "2026-12-18T08:00:00", cancelled_at: "2026-12-18T08:20:00",
    total_estimated: "20.00", verify_code: "123456", contact_phone: "13857128890",
    items: [{ category_name: "废铜", pricing_type: "weight", weight: "2.00", unit_price: "60.00", amount: "120.00", unit: "kg" }],
  },
];

// 1. 列表：全部 tab 保留已取消单，ongoing tab 单独发筛选参数，空态按钮跳 sell
{
  const page = makePage(ordersCfg);
  page.onShow();
  const mainReq = pending.find((r) => r.url === "/api/orders/mine" && r.data.status === "all");
  assert.ok(mainReq, "请求 /mine 携带 status=all 分页参数");
  const ongReq = pending.find((r) => r.data.status === "ongoing");
  assert.ok(ongReq, "额外拉进行中计数");
  ongReq.resolve({ items: [ORDERS[0]], total: 1 });
  mainReq.resolve({ items: ORDERS, total: 2 });
  await flush();
  assert.equal(page.data.list.length, 2, "已取消单不再被过滤掉");
  assert.equal(page.data.list[1].isCancel, true);
  assert.equal(page.data.ongoingCount, 1);

  page.onTab({ currentTarget: { dataset: { tab: "cancelled" } } });
  const cReq = pending.filter((r) => r.url === "/api/orders/mine" && r.data.status === "cancelled")[0];
  assert.ok(cReq, "切换已取消 tab 发 status=cancelled");
  cReq.resolve({ items: [ORDERS[1]], total: 1 });
  await flush();
  assert.equal(page.data.list.length, 1);

  // 取消订单二次确认
  page.onCancel({ currentTarget: { dataset: { id: 11 } } });
  assert.equal(calls.modal, 1);
  const cancelPost = pending.find((r) => r.url === "/api/orders/11/cancel");
  assert.ok(cancelPost, "确认后调 cancel 接口");
  cancelPost.resolve({});
  await flush();

  page.goSell();
  assert.equal(calls.navTo.pop(), "/pages/sell/sell");
}

// 2. 详情：6 格核销码 + 尾号 + 真实时间轴 + 单乘号明细 + 站长拨号 + 分享配置
{
  globalThis.getApp = () => ({ globalData: { site: { name: "仓笑", addr: "青山区建设一路128号", phone: "13812345678" } } });
  let phoneCalled = "";
  globalThis.wx.makePhoneCall = (o) => { phoneCalled = o.phoneNumber; };
  const page = makePage(detailCfg);
  page.onLoad({ id: 11 });
  page.onShow();
  pending.find((r) => r.url === "/api/orders/11").resolve(ORDERS[0]);
  await flush();
  const v = page.data.view;
  assert.deepStrictEqual(v.vcode, ["8", "2", "6", "4", "1", "9"], "6 位核销码拆 6 格");
  assert.equal(v.tail, "8890", "手机尾号末 4 位");
  assert.equal(v.timeline.length, 3);
  assert.equal(v.timeline[1].done, true);
  assert.equal(v.timeline[1].time, "12-23 09:51", "时间轴用真实 accepted_at");
  assert.equal(v.timeline[2].done, false);
  assert.equal(v.rows[0].qtyText, "12.5kg × ¥0.80/kg", "单乘号带单位");
  assert.equal((v.rows[0].qtyText.match(/×/g) || []).length, 1);
  assert.equal(v.receiptModel, null, "未结算单不渲染结算单预览");
  assert.equal(calls.navTo.length, 0, "无多余跳转");

  page.onCallSite();
  assert.equal(phoneCalled, "13812345678", "一键拨号调 wx.makePhoneCall 打站长电话");
  page.onCopyCode();
  assert.deepStrictEqual(calls.clipboard.pop(), "826419");
  const share = page.onShareAppMessage();
  assert.ok(share.path.indexOf("id=11") >= 0);
}

// 3. 已完成详情（m8）：抹零明细、实付金额、结算单预览模型含抹零与实付
{
  const page = makePage(detailCfg);
  const doneOrder = Object.assign({}, ORDERS[0], {
    status: "done", done_at: "2026-12-22T16:05:00", settled_at: "2026-12-22T16:05:00",
    settle_method: "wechat_transfer", settled_amount: "16.00", gross_amount: "16.32", discount_amount: "0.32",
    items: [
      { category_name: "纸板", pricing_type: "weight", weight: "12.40", unit_price: "0.80", amount: "9.92", unit: "kg" },
      { category_name: "塑料瓶", pricing_type: "weight", weight: "3.20", unit_price: "2.00", amount: "6.40", unit: "kg" },
    ],
  });
  page.onLoad({ id: 99 });
  pending.length = 0;
  page.loadOrder();
  pending.find((r) => r.url === "/api/orders/99").resolve(doneOrder);
  await flush();
  const v = page.data.view;
  assert.equal(v.isDone, true);
  assert.equal(v.discountText, "-¥0.32");
  assert.equal(v.grossText, "¥16.32");
  assert.equal(v.totalText, "¥16.00");
  assert.equal(v.timeline[2].done, true);
  assert.equal(v.receiptModel.discountText, "-¥0.32");
  assert.equal(v.receiptModel.rows[0].name, "纸板 12.4kg × 0.80", "预览明细行与 Golden m8 一致");
  assert.equal(v.methodText, "微信转账");
}

console.log("OK: orders-detail 列表/详情断言通过");
