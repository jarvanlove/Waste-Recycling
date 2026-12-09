// 预览托架：真实 API 数据 + 真实 utils + 页面 wxss（rpx→px/2），结构手工镜像 wxml，
// 仅供 Playwright 截图与原型并排核对 —— 非小程序运行时。
import { createRequire } from "node:module";
import { readFileSync, writeFileSync } from "node:fs";

const require = createRequire(import.meta.url);
const { groupPrices } = require("../../miniprogram/utils/group-prices.js");
const { togglePick, setQty, estimatedTotal, topMovers, lineAmountText } = require("../../miniprogram/utils/order-form.js");
const { groupByStatus, summaryLine, methodLine, statusMeta, timeText } = require("../../miniprogram/utils/order-view.js");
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

// ---------- 下单页（预选 纸板 12.5kg + 第一台家电 ×1，上门收） ----------
const prices = await (await fetch(`${BASE}/api/prices/today`)).json();
const groups = groupPrices(prices.items || []);
const priceMap = {};
for (const item of prices.items) {
  priceMap[item.category_name] = { category_id: item.category_id, price: item.unit_price, unit: item.unit, pricing_type: item.pricing_type };
}
const weightName = prices.items.find((i) => i.pricing_type === "weight").category_name;
const unitName = prices.items.find((i) => i.pricing_type === "unit").category_name;
let picked = {};
picked = togglePick(picked, weightName);
picked = setQty(picked, weightName, "12.5");
picked = togglePick(picked, unitName);
picked = setQty(picked, unitName, "1");
const movers = topMovers(prices.items);
const eff = prices.effective_date ? new Date(`${prices.effective_date}T00:00:00`) : null;
const slots = config.SLOTS.map((s) => ({ label: s, day: s.slice(0, 4), time: s.slice(5) }));

const sellRows = groups.map((g) => `
  <div class="cat-label">${esc(g.parent_name)}</div>
  ${g.items.map((it) => {
    const on = picked[it.category_name] !== undefined;
    const qty = picked[it.category_name] || "";
    const n = parseFloat(qty);
    const sub = on && Number.isFinite(n) && n > 0 ? `约 ¥${lineAmountText(it.unit_price, n)}` : "";
    return `
    <div class="row">
      <div class="row-left">
        <div class="check ${on ? "check-on" : ""}">${on ? '<span class="check-mark">✓</span>' : ""}</div>
        <span class="row-name ${on ? "row-name-on" : ""}">${esc(it.category_name)}</span>
      </div>
      <div class="row-price-wrap">
        <span class="row-price">¥${esc(it.priceText)}</span><span class="row-unit">/${esc(it.unit)}</span>
      </div>
    </div>
    ${on ? `
    <div class="qty-row">
      <span class="qty-label">${it.pricing_type === "unit" ? "数量" : "估重"}</span>
      <div class="qty-right">
        <input class="qty-input" value="${esc(qty)}" />
        <span class="qty-unit">${esc(it.unit)}</span>
        <span class="qty-sub">${esc(sub)}</span>
      </div>
    </div>` : ""}`;
  }).join("")}`).join("");

const sellBody = `
  <div class="section-head">
    <div class="head-left"><span class="section-title">今日价目</span><span class="section-note">选品类 · 填估重</span></div>
    <div class="head-right"><span class="head-date">${eff ? `${eff.getMonth() + 1}月${eff.getDate()}日` : ""}</span><span class="head-badge">${prices.effective_date && prices.effective_date === prices.date ? "今日已更新" : "沿用昨日价目"}</span></div>
  </div>
  <div class="movers">${movers.map((m) => `<span class="mover">${esc(m.category_name)} <span class="${m.chgUp ? "mover-up" : "mover-down"}">${esc(m.chgText)}</span></span>`).join("")}</div>
  ${sellRows}
  <div class="section-head"><span class="section-title">回收方式</span><span class="section-note">两种方式，价格一样</span></div>
  <div class="mode-tabs">
    <div class="mode-tab mode-tab-on">上门收<div class="mode-underline" style="transform:scaleX(1)"></div></div>
    <div class="mode-tab">送到站<div class="mode-underline" style="transform:scaleX(0)"></div></div>
  </div>
  <div class="slot-row">
    ${slots.map((s, i) => `<div class="slot-chip ${i === 1 ? "slot-chip-on" : ""}"><span>${esc(s.day)}</span><span class="slot-time">${esc(s.time)}</span></div>`).join("")}
  </div>
  <div class="addr-row"><span class="addr-tag">上门</span><input class="addr-input" placeholder="小区楼栋门牌 + 联系人与电话" /></div>
  <div class="footnote">估重只是预估，最终按师傅现场称重、按称重当日价目结算。</div>
  <div class="footer-box">
    <div class="footer-row">
      <div>
        <div class="est-label">预估金额</div>
        <div class="est-num">¥${estimatedTotal(picked, priceMap)}</div>
        <div class="est-note">以实际称重日价为准</div>
      </div>
      <div class="submit-btn">提交订单</div>
    </div>
    <div class="form-msg"></div>
  </div>`;
writeFileSync(new URL("./sell-preview.html", import.meta.url), shell(wxss("sell"), sellBody));

// ---------- 订单列表 ----------
const mine = await (await fetch(`${BASE}/api/orders/mine`, { headers: HEADERS })).json();
const live = (mine.items || []).filter((o) => o.status !== "cancelled");
const orderGroups = groupByStatus(live);
const listBody = `
  <div class="section-head"><span class="section-title">我的订单</span><span class="section-note">报价以实际称重日为准</span></div>
  ${orderGroups.map((g) => `
    <div class="group-label">${esc(g.label)} · ${g.orders.length}</div>
    ${g.orders.map((o) => {
      const meta = statusMeta(o.status);
      return `
      <div class="card">
        <div class="card-top"><span class="card-status ${meta.cls}">${esc(meta.label)}</span><span class="card-no">${esc(o.order_no)} · ${timeText(o.created_at)}</span></div>
        <div class="card-summary">${esc(summaryLine(o))}</div>
        <div class="card-bottom">
          <span class="card-meta">${esc(methodLine(o, config.SITE.name))}</span>
          <div class="card-right">
            <span class="card-amount"><span class="amount-label">${o.status === "done" ? "实付" : "预估"}</span>¥${esc(o.total_estimated)}</span>
            ${o.status === "pending" ? '<div class="cancel-btn">取消</div>' : ""}
          </div>
        </div>
      </div>`;
    }).join("")}`).join("")}
  <div class="footnote">订单按状态分组，待接单可随时取消。</div>`;
writeFileSync(new URL("./orders-preview.html", import.meta.url), shell(wxss("orders"), listBody));

// ---------- 订单详情（第一单：上门收） ----------
const detail = await (await fetch(`${BASE}/api/orders/${live[0].id}`, { headers: HEADERS })).json();
const dMeta = statusMeta(detail.status);
const reached = { pending: 1, accepted: 2, done: 3 }[detail.status] || 0;
const steps = [
  { label: "已下单", time: timeText(detail.created_at) },
  { label: detail.type === "dropoff" ? "到站确认" : "已接单", time: "" },
  { label: "已完成", time: "" },
].map((s, i) => ({ ...s, done: i < reached }));
const trimW = (w) => String(Number(w));
const detailBody = `
  <div class="head-block">
    <div class="status-big ${dMeta.cls}">${esc(dMeta.label)}</div>
    <div class="head-meta">
      <div>单号 ${esc(detail.order_no)}</div>
      <div>${esc(methodLine(detail, config.SITE.name))}</div>
      ${detail.address ? `<div>${esc(detail.address)}</div>` : ""}
    </div>
  </div>
  <div class="tl-wrap">
    ${steps.map((s, i) => `
    <div class="tl-row">
      <div class="tl-left"><div class="tl-dot ${s.done ? "tl-dot-done" : "tl-dot-todo"}"></div>${i < steps.length - 1 ? '<div class="tl-line"></div>' : ""}</div>
      <div class="tl-body"><span class="tl-label ${s.done ? "" : "tl-label-todo"}">${esc(s.label)}</span><span class="tl-time">${esc(s.time)}</span></div>
    </div>`).join("")}
  </div>
  <div class="section-head"><span class="section-title">明细</span><span class="section-note">按今日价预估</span></div>
  ${detail.items.map((it) => `
  <div class="item-row">
    <span class="item-name">${esc(it.category_name)}</span>
    <span class="item-qty">${it.pricing_type === "unit" ? `×${it.quantity}` : `${trimW(it.weight)}kg`} × ¥${esc(it.unit_price)}</span>
    <span class="item-amount">约 ¥${esc(it.amount)}</span>
  </div>`).join("")}
  <div class="total-row"><span class="total-label">预估合计</span><span class="total-num">¥${esc(detail.total_estimated)}</span></div>
  <div class="section-head"><span class="section-title">结算信息</span></div>
  <div class="kv-row"><span class="kv-key">结算状态</span><span class="kv-val">${detail.status === "done" ? "已结算" : "待站长称重结算"}</span></div>
  ${detail.status === "pending" ? '<div class="cancel-row"><div class="cancel-btn">取消订单</div></div>' : ""}
  <div class="footnote">页面金额为按今日价目的预估，最终按实际称重日价目结算。</div>`;
writeFileSync(new URL("./detail-preview.html", import.meta.url), shell(wxss("order-detail"), detailBody));

console.log("OK: qa/orders-flow/{sell,orders,detail}-preview.html");
