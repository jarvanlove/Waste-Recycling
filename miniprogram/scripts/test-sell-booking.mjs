// 0.23.0 下单两步流程与 Golden m3/m4 校验报错断言（node 直跑，Page/wx/request 全桩）
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const storage = {};
let pageConfig = null;
globalThis.Page = (cfg) => { pageConfig = cfg; };
let lastSwitchTab = "";
const toasts = [];
const navTitles = [];
globalThis.wx = {
  getStorageSync: (k) => (k in storage ? storage[k] : ""),
  setStorageSync: (k, v) => { storage[k] = v; },
  removeStorageSync: (k) => { delete storage[k]; },
  pageScrollTo: () => {},
  showToast: (o) => toasts.push(o.title),
  setNavigationBarTitle: (o) => navTitles.push(o.title),
  switchTab: (opts) => { lastSwitchTab = opts.url; },
  getClipboardData: (opts) => opts.success({ data: "王女士 阳光花园3栋2单元502室 138 5712 8890" }),
};

const reqMod = require("../utils/request.js");
let pending = [];
reqMod.request = (opts) => new Promise((resolve, reject) => pending.push({ ...opts, resolve, reject }));
require("../pages/sell/sell.js");

function makePage() {
  const page = Object.create(pageConfig);
  page.data = JSON.parse(JSON.stringify(pageConfig.data));
  page.setData = function (patch) { Object.assign(this.data, patch); };
  return page;
}
const flush = () => new Promise((r) => setTimeout(r, 0));

const PRICE_BODY = {
  date: "2026-12-23",
  effective_date: "2026-12-23",
  items: [
    { category_id: 1, category_name: "纸板", parent_name: "纸类", pricing_type: "weight", unit_price: "0.80", prev_price: "0.75", unit: "kg" },
    { category_id: 3, category_name: "塑料瓶", parent_name: "塑料", pricing_type: "weight", unit_price: "2.00", prev_price: "2.00", unit: "kg" },
    { category_id: 2, category_name: "旧空调", parent_name: "家电", pricing_type: "unit", unit_price: "150", prev_price: null, unit: "台" },
  ],
};

// --- 1. 上门两步 + m4 手机号报错 + 提交 payload ---
{
  const page = makePage();
  page.onLoad({ mode: "door" });
  assert.equal(page.data.mode, "home", "mode=door 参数落 home 上门模式");
  assert.equal(page.data.dateOptions.length, 3, "三档日期");
  assert.equal(page.data.slotOptions.length, 3, "三档时段");
  page.loadPrices();
  pending.find((p) => p.url === "/api/prices/today").resolve(PRICE_BODY);
  await flush();

  page.onNext();
  assert.equal(page.data.step, 1, "未勾选不能进第 2 步");
  assert.match(page.data.errorMsg, /勾选/);
  assert.equal(toasts.length, 0, "表单校验只出单一条内联错误条，不再叠弹 toast");
  page.clearError();
  assert.equal(page.data.errorMsg, "", "错误条可手动关闭");

  // 0.26.0：只勾选不填重量即计「已选 N 项」，chip 标「待填」，报错精确到品类名
  page.onToggle({ currentTarget: { dataset: { id: 1 } } });
  page.onToggle({ currentTarget: { dataset: { id: 3 } } });
  assert.equal(page.data.pickedCount, 2, "勾选 2 项未填重量时 pickedCount 也应为 2");
  assert.ok(page.data.pickedList.every((c) => /待填/.test(c.label)), "未填重量 chip 标注待填");
  page.onNext();
  assert.equal(page.data.step, 1, "缺估重仍不能进第 2 步");
  assert.match(page.data.errorMsg, /请填写「.*」的估重/, "缺估重报错精确到具体品类而非笼统提示未勾选");
  page.clearError();
  page.onToggle({ currentTarget: { dataset: { id: 1 } } });
  page.onToggle({ currentTarget: { dataset: { id: 3 } } });
  assert.equal(page.data.pickedCount, 0, "取消勾选后已选归零");

  // 0.26.0：全部 tab 的 rows 含分组标题行，切到具体分类则无标题行
  const groupRows = page.data.rows.filter((r) => r.isGroup);
  assert.ok(groupRows.length >= 2, "全部 tab 应有分组标题行");
  page.onTab({ currentTarget: { dataset: { tab: "纸类" } } });
  assert.ok(page.data.rows.every((r) => !r.isGroup), "具体大类 tab 不插分组标题行");
  page.onTab({ currentTarget: { dataset: { tab: "全部" } } });

  page.onToggle({ currentTarget: { dataset: { id: 1 } } });
  page.onQtyInput({ currentTarget: { dataset: { id: 1 } }, detail: { value: "12.5" } });
  page.onToggle({ currentTarget: { dataset: { id: 3 } } });
  page.onStepQty({ currentTarget: { dataset: { id: 3, dir: 1 } } });
  assert.equal(page._picked[3], "0.5", "按重首次 + 落步长 0.5");
  page.onStepQty({ currentTarget: { dataset: { id: 3, dir: 1 } } });
  assert.equal(page._picked[3], "1", "再 + 到 1kg");
  page.onQtyInput({ currentTarget: { dataset: { id: 3 } }, detail: { value: "3" } });
  assert.equal(page.data.pickedCount, 2);
  assert.equal(page.data.total, "16.00", "12.5*0.80 + 3*2.00 = 16.00");

  page.onNext();
  assert.equal(page.data.step, 2, "选品完成进入确认预约");
  assert.equal(page.data.errorMsg, "");

  // m4：缺手机号提交
  page.setData({ address: "阳光花园 3 栋 2 单元 502 室", contact_phone: "", contact_name: "王女士", remark: "纸箱已捆好放一楼门口" });
  const beforePosts = pending.filter((p) => p.url === "/api/orders").length;
  await page.onSubmit();
  assert.equal(page.data.errorTitle, "还差一项信息就能提交");
  assert.match(page.data.errorMsg, /11 位手机号/);
  assert.equal(page.data.errorField, "contact_phone");
  assert.match(page.data.errorSummary, /联系手机号/);
  assert.equal(pending.filter((p) => p.url === "/api/orders").length, beforePosts, "本地校验失败不发请求");

  page.onPhoneInput({ detail: { value: "13857128890" } });
  assert.equal(page.data.errorField, "", "输入手机号即时清除错误态");
  assert.equal(page.data.contact_phone, "13857128890");

  // 选明天 14:00–17:00 提交
  page.onDateSelect({ currentTarget: { dataset: { index: 1 } } });
  page.onSlotSelect({ currentTarget: { dataset: { label: "14:00–17:00" } } });
  assert.equal(page.data.timeSlot, "14:00–17:00");
  const p = page.onSubmit();
  const post = pending.filter((r) => r.url === "/api/orders")[0];
  assert.equal(post.method, "POST");
  assert.equal(post.data.type, "pickup");
  assert.equal(post.data.time_slot, "14:00–17:00");
  assert.equal(post.data.slot_date, page.data.slotDate);
  assert.equal(post.data.contact_phone, "13857128890");
  assert.equal(post.data.contact_name, "王女士");
  assert.equal(post.data.remark, "纸箱已捆好放一楼门口");
  assert.equal(post.data.items.length, 2);
  post.resolve({ id: 123 });
  await p;
  assert.equal(lastSwitchTab, "/pages/orders/orders", "下单成功跳订单 tab");
  assert.deepStrictEqual(page._picked, {}, "下单成功后清空勾选");

  // 422 服务端 detail 上屏常驻错误卡
  page.setData({ step: 2, address: "阳光花园 3 栋", contact_phone: "13857128890" });
  page._picked = { 1: "5" };
  page._refresh();
  const p2 = page.onSubmit();
  const post2 = pending.filter((r) => r.url === "/api/orders")[1];
  post2.reject({ data: { detail: "该时段已过，请选择其他时间" } });
  await p2;
  assert.match(page.data.errorMsg, /该时段已过/);
  assert.match(page.data.errorSummary, /提交未成功/);
  assert.equal(page.data.submitting, false);
}

// --- 2. 粘贴整段地址自动拆分 + 地址簿选择拆字段 ---
{
  const page = makePage();
  page.onLoad({ mode: "door" });
  page.onPasteAddress();
  assert.equal(page.data.contact_phone, "13857128890");
  assert.equal(page.data.contact_name, "王女士");
  assert.ok(page.data.address.indexOf("阳光花园") >= 0);

  const p2 = makePage();
  p2.onLoad({ mode: "door" });
  p2.loadAddresses();
  pending.filter((r) => r.url === "/api/addresses").pop().resolve({
    items: [{ id: 5, tag: "家", text: "建设一路 128 号", contact_name: "陈女士", phone: "13912345678", contact: "陈女士 13912345678" }],
  });
  await flush();
  assert.equal(p2.data.addrSel, 5, "干净页默认选中地址簿首项");
  assert.equal(p2.data.contact_phone, "13912345678", "默认簿首自动带出手机号");
  p2.onAddrSelect({ currentTarget: { dataset: { sel: 5 } } });
  assert.equal(p2.data.address, "建设一路 128 号");
  assert.equal(p2.data.contact_phone, "13912345678");
}

// --- 3. 送到站提交 dropoff 不带预约时段/上门地址 ---
{
  const page = makePage();
  page.onLoad({ mode: "station" });
  assert.equal(page.data.mode, "station");
  page.loadPrices();
  pending.filter((r) => r.url === "/api/prices/today").pop().resolve(PRICE_BODY);
  await flush();
  page.onToggle({ currentTarget: { dataset: { id: 2 } } });
  page.onQtyInput({ currentTarget: { dataset: { id: 2 } }, detail: { value: "1" } });
  page.onNext();
  assert.equal(page.data.step, 2);
  const p = page.onSubmit();
  const post = pending.filter((r) => r.url === "/api/orders").pop();
  assert.equal(post.data.type, "dropoff");
  assert.equal(post.data.time_slot, null);
  assert.equal(post.data.address, null);
  post.reject({ data: { detail: "测试中止" } });
  await p;
  assert.match(page.data.errorMsg, /测试中止/);
}

console.log("OK: sell-booking 两步预约/报错/粘贴/提交断言通过");

// --- 4. 上门收 vs 送到站入口区分、导航标题与上一步/第2步切换 ---
{
  navTitles.length = 0;
  const pDoor = makePage();
  pDoor.onLoad({ mode: "door" });
  assert.equal(navTitles[navTitles.length - 1], "上门收", "door 入口导航标题为上门收");
  const bDoor = pending.length;
  pDoor.loadPrices();
  pending[bDoor].resolve(PRICE_BODY);
  await flush();
  pDoor.onToggle({ currentTarget: { dataset: { id: 1 } } });
  pDoor.onQtyInput({ currentTarget: { dataset: { id: 1 } }, detail: { value: "5" } });
  pDoor.onNext();
  assert.equal(pDoor.data.step, 2);
  assert.equal(navTitles[navTitles.length - 1], "确认上门预约", "door 第2步标题");
  pDoor.onMode({ currentTarget: { dataset: { mode: "station" } } });
  assert.equal(pDoor.data.mode, "station", "第2步就地切换送到站");
  assert.equal(navTitles[navTitles.length - 1], "确认送到站", "切到送到站后第2步标题同步");
  pDoor.onBackStep();
  assert.equal(pDoor.data.step, 1, "上一步回选品页");
  assert.equal(navTitles[navTitles.length - 1], "送到站", "回退后标题随当前模式");
  assert.ok(Object.keys(pDoor._picked).length > 0, "回退保留已勾选品类");

  const pStation = makePage();
  pStation.onLoad({ mode: "station" });
  assert.equal(navTitles[navTitles.length - 1], "送到站", "station 入口导航标题为送到站");
  const bSt = pending.length;
  pStation.loadPrices();
  pending[bSt].resolve(PRICE_BODY);
  await flush();
  pStation.onToggle({ currentTarget: { dataset: { id: 1 } } });
  pStation.onQtyInput({ currentTarget: { dataset: { id: 1 } }, detail: { value: "6" } });
  pStation.onNext();
  assert.equal(navTitles[navTitles.length - 1], "确认送到站", "station 第2步标题");
}
