// 问一问页页面逻辑断言：Page/wx/request 桩，node 直接运行
// 覆盖：发送流程（typing 闸/失败兜底）、日期注、卡片 tap 交接 sell_prefill
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);

// --- wx / Page 桩 ---
const storage = {};
let navigations = [];
global.wx = {
  setStorageSync(key, value) { storage[key] = value; },
  getStorageSync(key) { return storage[key]; },
  removeStorageSync(key) { delete storage[key]; },
  navigateTo(opts) { navigations.push(opts.url); },
};
let pageConfig = null;
global.Page = (cfg) => { pageConfig = cfg; };

// --- request 桩 ---
const reqPath = require.resolve("../utils/request.js");
const reqMod = require(reqPath);
let pending = [];
reqMod.request = (opts) => new Promise((resolve, reject) => {
  pending.push({ ...opts, resolve, reject });
});
// ask.js 在 require 时解构 request —— 必须先替换再加载
require("../pages/ask/ask.js");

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
const AC_CARD = { category_id: 7, category_name: "旧空调", quantity: 1, price_text: "预估 ¥150.00" };

// --- 1. onLoad 拉价目日期 ---
{
  pending = [];
  const page = makePage();
  page.onLoad();
  assert.strictEqual(pending.length, 1);
  assert.strictEqual(pending[0].url, "/api/prices/today");
  pending[0].resolve({ effective_date: "2026-12-08", date: "2026-12-08" });
  await flush();
  assert.strictEqual(page.data.dateText, "12月8日");
}

// --- 2. 发送：先打字指示，回复归位后追加 agent 气泡（含卡片）---
{
  pending = [];
  const page = makePage();
  page.setData({ input: "旧空调多少钱" });
  page.onSend();
  assert.strictEqual(page.data.typing, true, "发送后立即进入打字指示");
  assert.strictEqual(page.data.messages.length, 1, "user 气泡先上");
  assert.strictEqual(page.data.messages[0].from, "user");
  assert.strictEqual(page.data.input, "", "发送后清空输入");
  // 打字中再发 → 不追加
  page.setData({ input: "再问一句" });
  page.onSend();
  assert.strictEqual(page.data.messages.length, 1, "typing 中禁止重复发送");
  const chatReq = pending.find((p) => p.url === "/api/agent/chat");
  chatReq.resolve({ reply: "旧空调今日 ¥150.00/台，按件一口价。以实际称重日价为准。", card: AC_CARD });
  await flush();
  assert.strictEqual(page.data.typing, false);
  assert.strictEqual(page.data.messages.length, 2);
  assert.strictEqual(page.data.messages[1].from, "agent");
  assert.deepStrictEqual(page.data.messages[1].card, AC_CARD);
}

// --- 3. 空输入/纯空格不发送 ---
{
  const page = makePage();
  page.setData({ input: "   " });
  page.onSend();
  assert.strictEqual(page.data.messages.length, 0);
}

// --- 4. 请求失败 → 失败提示气泡，typing 复位 ---
{
  pending = [];
  const page = makePage();
  page.setData({ input: "纸皮多少钱" });
  page.onSend();
  pending.find((p) => p.url === "/api/agent/chat").reject({ statusCode: 503 });
  await flush();
  assert.strictEqual(page.data.typing, false);
  const last = page.data.messages[page.data.messages.length - 1];
  assert.strictEqual(last.from, "agent");
  assert.match(last.text, /没问成/);
}

// --- 5. 卡片 tap：storage 交接 + navigateTo + 已点状态 ---
{
  pending = [];
  navigations = [];
  const page = makePage();
  page.setData({ input: "旧空调多少钱" });
  page.onSend();
  pending.find((p) => p.url === "/api/agent/chat").resolve({ reply: "…", card: AC_CARD });
  await flush();
  page.onCardTap({ currentTarget: { dataset: { idx: 1 } } });
  assert.deepStrictEqual(storage.sell_prefill, {
    category_id: 7, category_name: "旧空调", quantity: 1,
  }, "storage 交接草稿（价格不下发，sell 按当日价目算）");
  assert.deepStrictEqual(navigations, ["/pages/sell/sell"]);
  assert.strictEqual(page.data.usedCards[1], true, "卡片标记已点");
  assert.strictEqual(page.data.messages[1].cardAction, "已填进下单页", "action 文案切换");
}

console.log("OK: ask-page 断言通过");
