import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const require = createRequire(import.meta.url);
const { statusMeta } = require("../utils/order-view.js");
const root = join(dirname(fileURLToPath(import.meta.url)), "..");

// 未知状态码不得裸回英文 code，统一中文兜底
const fallback = statusMeta("shipped_oversea");
assert.ok(!fallback.label.includes("shipped_oversea"), "statusMeta 未知状态回退不能含英文 code");
assert.match(fallback.label, /^[一-龥]+$/, "statusMeta 未知状态回退必须是纯中文");
assert.equal(statusMeta("done").label, "已完成", "已知状态映射不受影响");

// 小程序各页 wxml：无 YYYY-MM-DD / LLM / AI 帮您 等术语；首页无大字品牌重复块；卖品保留模式切换胶囊但无复读提示行
for (const pageDir of readdirSync(join(root, "pages"))) {
  const dir = join(root, "pages", pageDir);
  for (const f of readdirSync(dir)) {
    if (!f.endsWith(".wxml")) continue;
    const wxml = readFileSync(join(dir, f), "utf-8");
    assert.ok(!/YYYY-MM-DD|LLM|\bAI\b/.test(wxml), `${pageDir}/${f} 不应出现英文技术术语`);
  }
}
const homeWxml = readFileSync(join(root, "pages/home/home.wxml"), "utf-8");
assert.ok(!homeWxml.includes("home-title"), "首页原生导航栏已显示仓笑，页内不再放大字品牌名");
const sellWxml = readFileSync(join(root, "pages/sell/sell.wxml"), "utf-8");
assert.ok(sellWxml.includes("mode-seg"), "卖品页保留上门收/送到站切换胶囊");
assert.ok(!sellWxml.includes("mode-hint"), "卖品页不再重复解释当前模式的提示行");

console.log("PASS test-ui-copy-rules.mjs");
