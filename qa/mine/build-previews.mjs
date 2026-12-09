// 预览托架：真实 API 数据 + 真实 utils + 页面 wxss（rpx→px/2），结构手工镜像 wxml，
// 仅供 Playwright 截图与原型并排核对 —— 非小程序运行时。
// 依赖 dev 数据：preview-user 有 2 条地址 + ≥1 条已结算订单。
import { createRequire } from "node:module";
import { readFileSync, writeFileSync } from "node:fs";

const require = createRequire(import.meta.url);
const { buildSettleRecords } = require("../../miniprogram/utils/mine-view.js");
const config = require("../../miniprogram/config.js");

const BASE = process.env.PREVIEW_BASE || "http://localhost:8000";
const HEADERS = { "Authorization": "Bearer mock-preview-user" };

const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;");
const wxss = (page) =>
  readFileSync(new URL(`../../miniprogram/pages/${page}/${page}.wxss`, import.meta.url), "utf8")
    .replace(/(\d+(?:\.\d+)?)rpx/g, (_, n) => `${Number(n) / 2}px`)
    .replace(/^\.page\b/m, "body");
const shell = (css, body) => `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8" />
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@300;400;500&family=Noto+Serif+SC:wght@400;600&display=swap" rel="stylesheet" />
<style>body { margin: 0; font-family: "Noto Sans SC", -apple-system, "PingFang SC", sans-serif; }
${css}</style></head><body>${body}</body></html>`;

const addrBody = await (await fetch(`${BASE}/api/addresses`, { headers: HEADERS })).json();
const addresses = addrBody.items || [];
const ordersBody = await (await fetch(`${BASE}/api/orders/mine`, { headers: HEADERS })).json();
const records = buildSettleRecords(ordersBody.items || []);
if (addresses.length < 2 || records.length < 1) {
  throw new Error(`dev 数据不足：addresses=${addresses.length} records=${records.length}（需要 2 地址 + 1 结算单）`);
}

// ---------- 我的页 ----------
const mineBody = `
  <div class="user-row">
    <div class="avatar">青</div>
    <div><div class="user-name">微信用户</div></div>
  </div>
  <div class="section-head"><span class="section-title">地址管理</span><span class="section-note">${addresses.length} 条</span></div>
  ${addresses.map((a) => `
  <div class="addr-row">
    <div class="addr-top">
      <span class="addr-tag">${esc(a.tag)}</span>
      <span class="addr-text">${esc(a.text)}</span>
      <span class="addr-del">×</span>
    </div>
    <div class="addr-contact">${esc(a.contact)}</div>
  </div>`).join("")}
  <div class="add-addr">+ 新增地址</div>
  <div class="addr-msg"></div>
  <div class="section-head"><span class="section-title">结算记录</span><span class="section-note">线下结算 · 系统记账</span></div>
  ${records.map((r) => `
  <div class="rec-row">
    <div>
      <div class="rec-date">${esc(r.date)}</div>
      <div class="rec-summary">${esc(r.summary)}</div>
    </div>
    <div class="rec-right">
      <div class="rec-amount">¥${esc(r.amountText)}</div>
      <div class="rec-method">${esc(r.methodText)}</div>
    </div>
  </div>`).join("")}
  <div class="section-head"><span class="section-title">关于</span></div>
  <div class="about-row"><span class="about-label">营业时间</span><span class="about-value">${esc(config.SITE.hours)}</span></div>
  <div class="about-row"><span class="about-label">站点地址</span><div class="about-value"><div>${esc(config.SITE.addr)}</div><div>${esc(config.SITE.name)}</div></div></div>
  <div class="footnote">结算金额以实际称重日价目为准，站长付款后记账。</div>`;
writeFileSync(new URL("./mine-preview.html", import.meta.url), shell(wxss("mine"), mineBody));

// ---------- 下单页地址区（上门收 · 地址簿 radio 列表，首项选中） ----------
const slots = config.SLOTS.map((s) => ({ label: s, day: s.slice(0, 4), time: s.slice(5) }));
const sellBody = `
  <div class="section-head"><span class="section-title">回收方式</span><span class="section-note">两种方式，价格一样</span></div>
  <div class="mode-tabs">
    <div class="mode-tab mode-tab-on">上门收<div class="mode-underline" style="transform:scaleX(1)"></div></div>
    <div class="mode-tab">送到站<div class="mode-underline" style="transform:scaleX(0)"></div></div>
  </div>
  <div class="slot-row">
    ${slots.map((s, i) => `<div class="slot-chip ${i === 1 ? "slot-chip-on" : ""}"><span>${esc(s.day)}</span><span class="slot-time">${esc(s.time)}</span></div>`).join("")}
  </div>
  ${addresses.map((a, i) => `
  <div class="addr-pick">
    <div class="radio"><div class="radio-dot" style="transform:scale(${i === 0 ? 1 : 0})"></div></div>
    <div class="addr-pick-body">
      <div class="addr-pick-top">
        <span class="addr-tag">${esc(a.tag)}</span>
        <span class="addr-pick-text">${esc(a.text)}</span>
      </div>
      <div class="addr-pick-contact">${esc(a.contact)}</div>
    </div>
  </div>`).join("")}
  <div class="addr-pick">
    <div class="radio"><div class="radio-dot" style="transform:scale(0)"></div></div>
    <div class="addr-pick-body">
      <div class="addr-pick-top"><span class="addr-pick-text">其他地址（手输）</span></div>
    </div>
  </div>
  <div class="footnote">估重只是预估，最终按师傅现场称重、按称重当日价目结算。</div>`;
writeFileSync(new URL("./sell-addr-preview.html", import.meta.url), shell(wxss("sell"), sellBody));

console.log("OK: qa/mine/{mine,sell-addr}-preview.html");
