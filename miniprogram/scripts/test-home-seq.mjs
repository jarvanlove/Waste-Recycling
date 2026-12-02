// home 页请求时序：旧请求不得覆盖新请求的结果
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const flush = () => new Promise((r) => setTimeout(r, 0));

const pendingRequests = [];
globalThis.wx = {
  request: (opts) => pendingRequests.push(opts),
  getStorageSync: () => "",
  setStorageSync: () => {},
};
let pageConfig = null;
globalThis.Page = (cfg) => { pageConfig = cfg; };

require("../pages/home/home.js");

function newPage() {
  const page = Object.create(pageConfig);
  page.data = JSON.parse(JSON.stringify(pageConfig.data));
  page.setData = function (patch) { Object.assign(this.data, patch); };
  return page;
}

const ITEMS = {
  data: { date: "2026-12-02", items: [
    { category_id: 1, category_name: "纸板", parent_name: "纸类", pricing_type: "weight", unit_price: "0.80", unit: "kg" },
  ] },
};

// 场景一：旧请求先失败，新请求后成功
const page = newPage();
page.onShow();
page.onShow();
assert.equal(pendingRequests.length, 2);
pendingRequests[0].fail({ errMsg: "timeout" });
await flush();
assert.equal(page.data.loadFailed, false, "旧请求的失败不得置 loadFailed");
pendingRequests[1].success(ITEMS);
await flush();
assert.equal(page.data.loadFailed, false);
assert.equal(page.data.groups.length, 1, "新请求成功后必须展示价目");

// 场景二：新请求先成功，旧请求迟到失败
const page2 = newPage();
page2.onShow();
page2.onShow();
pendingRequests[3].success(ITEMS);
await flush();
pendingRequests[2].fail({ errMsg: "timeout" });
await flush();
assert.equal(page2.data.loadFailed, false, "旧请求的迟到失败不得顶掉已展示的价目");
assert.equal(page2.data.groups.length, 1);

console.log("OK: home 请求时序断言通过");
