// 预览托架：真实 API 数据 + 真实 group-prices.js + home.wxss（rpx→px/2），
// 结构手工镜像 home.wxml，仅供 Playwright 截图与原型并排核对 —— 非小程序运行时。
import { createRequire } from "node:module";
import { readFileSync, writeFileSync } from "node:fs";

const require = createRequire(import.meta.url);
const { groupPrices } = require("../../miniprogram/utils/group-prices.js");

const WEEKDAYS = ["日", "一", "二", "三", "四", "五", "六"];
const BASE = process.env.PREVIEW_BASE || "http://localhost:8000";

const data = await (await fetch(`${BASE}/api/prices/today`)).json();
const allGroups = groupPrices(data.items || []);
const eff = data.effective_date ? new Date(`${data.effective_date}T00:00:00`) : null;
const effLabel = eff ? `${eff.getMonth() + 1}月${eff.getDate()}日` : "";
const dateText = effLabel ? `今日价 ${effLabel}` : "";
const sectionDate = eff ? `${effLabel}（周${WEEKDAYS[eff.getDay()]}）` : "";
const badgeText = data.effective_date && data.effective_date === data.date ? "今日已更新" : "沿用昨日价目";
const tabs = ["全部", ...allGroups.map((g) => g.parent_name)];

// home.wxss → 浏览器可用 CSS：rpx ÷ 2 = px；page 选择器换成 body
const wxss = readFileSync(new URL("../../miniprogram/pages/home/home.wxss", import.meta.url), "utf8")
  .replace(/(\d+(?:\.\d+)?)rpx/g, (_, n) => `${Number(n) / 2}px`)
  .replace(/^\.page\b/m, "body");

const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;");
const rows = allGroups.map((g) => `
  <div class="cat-label">${esc(g.parent_name)}</div>
  ${g.items.map((p) => `
  <div class="row">
    <span class="row-name">${esc(p.category_name)}</span>
    <div class="row-price-wrap">
      <span class="row-price">¥${esc(p.priceText)}</span>
      <span class="row-unit">/${esc(p.unit)}</span>
      ${p.chgText ? `<span class="row-chg ${p.chgUp ? "chg-up" : "chg-down"}">${esc(p.chgText)}</span>` : ""}
    </div>
  </div>`).join("")}
`).join("");

const html = `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8" />
<style>
body { margin: 0; font-family: "Noto Sans SC", -apple-system, "PingFang SC", sans-serif; }
${wxss}
</style>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@300;400;500&family=Noto+Serif+SC:wght@400;600&display=swap" rel="stylesheet" />
</head><body>
  <div class="hero-wrap">
    <img class="hero-img" src="../../miniprogram/assets/hero.jpg" style="object-fit:cover" />
    <div class="tagline">家里的废品，</div>
    <div class="tagline">今天值多少钱？</div>
    <div class="date-line">${esc(dateText)}</div>
  </div>
  <div class="section-head">
    <span class="section-title">今日价目</span>
    <span class="section-date">${esc(sectionDate)}</span>
    <span class="section-badge">${esc(badgeText)}</span>
  </div>
  <div class="tabs">
    ${tabs.map((t, i) => `<div class="tab ${i === 0 ? "tab-on" : ""}">${esc(t)}${i === 0 ? '<div class="tab-underline"></div>' : ""}</div>`).join("")}
  </div>
  ${rows}
  <div class="footnote">
    <div>价格每日更新，报价以实际称重日为准。</div>
    <div>家电按台一口价，其余按公斤计。</div>
  </div>
  <div class="footer-box">
    <div class="btn-row">
      <div class="btn-base btn-primary">上门收</div>
      <div class="btn-base btn-ghost">送到站</div>
    </div>
    <div class="agent-line"><span>不知道值多少？</span><span class="agent-link">问一问 →</span></div>
  </div>
</body></html>`;

writeFileSync(new URL("./mp-home-preview.html", import.meta.url), html);
console.log("OK: qa/prices-rework/mp-home-preview.html");
