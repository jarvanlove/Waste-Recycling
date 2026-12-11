// 预览托架：真实 API 对话数据 + 页面 wxss（rpx→px/2），结构手工镜像 wxml，
// 仅供 Playwright 截图与原型并排核对 —— 非小程序运行时。
import { readFileSync, writeFileSync } from "node:fs";

const BASE = process.env.PREVIEW_BASE || "http://localhost:8000";
const HEADERS = { "Authorization": "Bearer mock-preview-user", "Content-Type": "application/json" };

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

const prices = await (await fetch(`${BASE}/api/prices/today`)).json();
const eff = prices.effective_date ? new Date(`${prices.effective_date}T00:00:00`) : null;
const dateText = eff ? `${eff.getMonth() + 1}月${eff.getDate()}日` : "";
if (!dateText) throw new Error("dev 库无今日价目，预览无法生成");

const ask = async (message) => {
  const resp = await fetch(`${BASE}/api/agent/chat`, {
    method: "POST", headers: HEADERS, body: JSON.stringify({ message }),
  });
  return resp.json();
};
const r1 = await ask("旧空调多少钱？");
const r2 = await ask("纸板呢");
const r3 = await ask("我的单到哪了");
const r4 = await ask("今日金价多少");
if (!r1.card) throw new Error("旧空调应出草稿卡片");

const messages = [
  { from: "user", text: "旧空调多少钱？" },
  { from: "agent", text: r1.reply, card: r1.card },
  { from: "user", text: "纸板呢" },
  { from: "agent", text: r2.reply, card: null },
  { from: "user", text: "我的单到哪了" },
  { from: "agent", text: r3.reply, card: null },
  { from: "user", text: "今日金价多少" },
  { from: "agent", text: r4.reply, card: null },
];

const askBody = `
  <div class="head-note">AI 报价与订单查询 · 今日价目（${esc(dateText)}）</div>
  <div class="msg-list">
    ${messages.map((m) => `
    <div class="msg-row ${m.from === "user" ? "msg-row-user" : "msg-row-agent"}">
      <div class="bubble ${m.from === "user" ? "bubble-user" : "bubble-agent"}">
        <div class="bubble-text">${esc(m.text)}</div>
        ${m.card ? `
        <div class="draft-card">
          <div class="card-title">下单草稿已填好</div>
          <div class="card-body">
            <span class="card-item">${esc(m.card.category_name)} ×${m.card.quantity}</span>
            <span class="card-price">${esc(m.card.price_text)}</span>
          </div>
          <div class="card-action">点这张卡片 → 预填下单页</div>
        </div>` : ""}
      </div>
    </div>`).join("")}
  </div>
  <div class="input-bar">
    <div class="chat-input">问一句，比如：旧空调多少钱</div>
    <div class="send-btn">发送</div>
  </div>`;
writeFileSync(new URL("./ask-preview.html", import.meta.url), shell(wxss("ask"), askBody));

console.log("OK: qa/ask/ask-preview.html");
