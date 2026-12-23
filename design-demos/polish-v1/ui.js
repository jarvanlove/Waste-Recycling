// 纯手写内联 SVG 图标集（零第三方图标库，统一 24 viewBox、round 线帽）
const ICONS = {
  home: '<path d="M3.5 10.5L12 3.5l8.5 7"/><path d="M5.5 9v10.5h13V9"/><path d="M9.5 19.5v-5h5v5"/>',
  list: '<path d="M8 6h12M8 12h12M8 18h12"/><circle cx="3.8" cy="6" r="1" fill="currentColor"/><circle cx="3.8" cy="12" r="1" fill="currentColor"/><circle cx="3.8" cy="18" r="1" fill="currentColor"/>',
  user: '<circle cx="12" cy="8" r="3.6"/><path d="M4.5 20c1.4-3.4 4.2-5 7.5-5s6.1 1.6 7.5 5"/>',
  phone: '<path d="M6.5 3.5h3l1.5 4.5-2 1.5a12.5 12.5 0 005.5 5.5l1.5-2 4.5 1.5v3a2 2 0 01-2.2 2A16.5 16.5 0 014.5 5.7a2 2 0 012-2.2z"/>',
  copy: '<rect x="8.5" y="8.5" width="11" height="11" rx="2"/><path d="M15.5 5.5v-1a1 1 0 00-1-1h-10a1 1 0 00-1 1v10a1 1 0 001 1h1" transform="translate(1 1)"/>',
  pin: '<path d="M12 21s-6.5-5.6-6.5-11a6.5 6.5 0 0113 0c0 5.4-6.5 11-6.5 11z"/><circle cx="12" cy="10" r="2.4"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5.2l3.4 2"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  chevronR: '<path d="M9 5l7 7-7 7"/>',
  chevronL: '<path d="M15 5l-7 7 7 7"/>',
  chevronD: '<path d="M6 9l6 6 6-6"/>',
  scale: '<path d="M4 19h16"/><path d="M12 5v14"/><path d="M6 7h12"/><path d="M6 7l-2.8 6h5.6L6 7z"/><path d="M18 7l-2.8 6h5.6L18 7z"/>',
  wallet: '<rect x="3" y="6" width="18" height="13" rx="2.5"/><path d="M16 6V5a2 2 0 00-2-2H5a2 2 0 00-2 2v2"/><circle cx="16.5" cy="12.5" r="1" fill="currentColor"/>',
  chat: '<path d="M4 6.5A2.5 2.5 0 016.5 4h11A2.5 2.5 0 0120 6.5v8a2.5 2.5 0 01-2.5 2.5H11l-4.5 3.5V17H6.5A2.5 2.5 0 014 14.5v-8z"/><path d="M8 9h8M8 12.5h5"/>',
  send: '<path d="M4 12l16-7.5-5.5 15-3-6-7.5-1.5z"/><path d="M11.5 13.5L20 4.5"/>',
  bell: '<path d="M6 9a6 6 0 0112 0c0 5 2 6.5 2 6.5H4S6 14 6 9z"/><path d="M10 19a2 2 0 004 0"/>',
  printer: '<path d="M7 8V3.5h10V8"/><rect x="3.5" y="8" width="17" height="8.5" rx="2"/><path d="M7 13.5h10v7H7z"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5L20.5 20.5"/>',
  menu: '<path d="M4 6.5h16M4 12h16M4 17.5h16"/>',
  logout: '<path d="M14 4h4.5A1.5 1.5 0 0120 5.5v13a1.5 1.5 0 01-1.5 1.5H14"/><path d="M10 8l-4 4 4 4M6 12h10"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  alert: '<circle cx="12" cy="12" r="9"/><path d="M12 7.5V13"/><circle cx="12" cy="16.5" r="1" fill="currentColor"/>',
  edit: '<path d="M4 20h4l11-11a2.1 2.1 0 00-3-3L5 17v3z"/><path d="M13.5 6.5l3 3"/>',
  image: '<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="M4 17l5-4.5 3.5 3 2.5-2 5 4"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  eye: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
  box: '<path d="M3.5 7.5L12 3l8.5 4.5v9L12 21l-8.5-4.5v-9z"/><path d="M3.5 7.5L12 12l8.5-4.5M12 12v9"/>',
  layers: '<path d="M12 3l9 4.8-9 4.8-9-4.8L12 3z"/><path d="M3 12.5l9 4.8 9-4.8M3 16.8l9 4.8 9-4.8"/>',
  calendar: '<rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
  nav: '<path d="M4 11l16-7-5 16-3.5-6.5L4 11z"/>',
  settings: '<circle cx="12" cy="12" r="3.2"/><path d="M12 3v2.4M12 18.6V21M3 12h2.4M18.6 12H21M5.6 5.6l1.7 1.7M16.7 16.7l1.7 1.7M18.4 5.6l-1.7 1.7M7.3 16.7l-1.7 1.7"/>',
  yuan: '<circle cx="12" cy="12" r="9"/><path d="M8.5 7.5L12 12l3.5-4.5M12 12v5M8.5 13.5h7M8.5 16h7"/>',
  arrowUp: '<path d="M12 19V5M6 11l6-6 6 6"/>',
  filter: '<path d="M4 6h16M7 12h10M10 18h4"/>',
  shield: '<path d="M12 3l7.5 3v6c0 4.8-3.2 8-7.5 9-4.3-1-7.5-4.2-7.5-9V6L12 3z"/><path d="M9 12l2 2 4-4"/>',
  file: '<path d="M6 3h8l4 4v14H6V3z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>',
  trash: '<path d="M4 7h16M9 7V4h6v3M6.5 7l1 13h9l1-13"/>',
  sort: '<path d="M4 7h9M4 12h6M4 17h3"/><path d="M17 5v14M13 15l4 4 4-4"/>',
};

function icon(name, size = 20, sw = 1.8) {
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round">${ICONS[name] || ""}</svg>`;
}

function statusbar() {
  return `<div class="p-status"><span class="num">9:41</span>
    <div class="p-status-r">
      <svg width="17" height="11" viewBox="0 0 17 11" fill="currentColor"><rect x="0" y="7" width="3" height="4" rx="0.8"/><rect x="4.5" y="5" width="3" height="6" rx="0.8"/><rect x="9" y="2.5" width="3" height="8.5" rx="0.8"/><rect x="13.5" y="0" width="3" height="11" rx="0.8"/></svg>
      <svg width="24" height="11" viewBox="0 0 25 12"><rect x="0.5" y="0.5" width="21" height="11" rx="3" fill="none" stroke="currentColor" stroke-opacity="0.4"/><rect x="2" y="2" width="16" height="8" rx="1.6" fill="currentColor"/><rect x="22.5" y="4" width="1.8" height="4" rx="0.9" fill="currentColor" fill-opacity="0.4"/></svg>
    </div></div>`;
}

function capsule() {
  return `<div class="p-capsule">
    <svg width="18" height="5" viewBox="0 0 18 5"><circle cx="2.5" cy="2.5" r="2" fill="#1a1a18"/><circle cx="9" cy="2.5" r="2" fill="#1a1a18"/><circle cx="15.5" cy="2.5" r="2" fill="#1a1a18"/></svg>
    <div style="width:1px;height:16px;background:rgba(26,26,24,.12)"></div>
    <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="#1a1a18" stroke-width="1.5"><circle cx="8" cy="8" r="6"/><circle cx="8" cy="8" r="2" fill="#1a1a18"/></svg>
  </div>`;
}

function mpNav(title, back = true) {
  return `<div class="p-nav">${back ? `<div class="p-back">${icon("chevronL", 22, 2)}</div>` : `<div style="width:32px"></div>`}<div class="p-nav-title">${title}</div>${capsule()}</div>`;
}

function mpTabbar(active = "home") {
  const items = [["home", "首页", "home"], ["orders", "订单", "list"], ["mine", "我的", "user"]];
  return `<div class="p-tabbar">${items.map(([k, label, ic]) =>
    `<div class="p-tab ${active === k ? "on" : ""}"><div class="p-tab-ic">${icon(ic, 21, active === k ? 2 : 1.7)}</div><span>${label}</span></div>`
  ).join("")}</div>`;
}

function mpSlot(id, title, tag, inner, opts = {}) {
  const tab = opts.tab === null ? "" : mpTabbar(opts.tab || "home");
  const nav = opts.nav === "none" ? "" : mpNav(opts.title || "仓笑", opts.back !== false);
  const body = opts.raw
    ? inner
    : `${statusbar()}${nav}<div class="p-body">${inner}</div>${tab}`;
  return `<div class="slot" id="slot-${id}"><div class="slot-cap">${id}　${title.replace(/ · /g, "：")}<span class="slot-tag">${tag}</span></div><div class="phone" id="${id}">${body}</div></div>`;
}

const NAV_ITEMS = [
  ["orders", "订单看板", "list"],
  ["desk", "称重结算台", "scale"],
  ["prices", "今日价目", "yuan"],
  ["credits", "欠款管理", "wallet"],
  ["inventory", "库存与混装", "box"],
  ["ledger", "流水账", "file"],
  ["settings", "设置", "settings"],
];

function adminSlot(id, title, tag, activeNav, topbar, content, opts = {}) {
  const nav = NAV_ITEMS.map(([k, label, ic]) =>
    `<div class="d-nav-i ${activeNav === k ? "on" : ""}">${icon(ic, 18, 1.8)}<span>${label}</span>${k === "orders" ? `<span class="d-nav-badge">4</span>` : ""}${k === "credits" ? `<span class="d-nav-badge" style="background:var(--ochre-bg);color:var(--ochre)">3</span>` : ""}</div>`
  ).join("");
  const overlay = opts.overlay || "";
  return `<div class="slot" id="slot-${id}"><div class="slot-cap">${id}　${title.replace(/ · /g, "：")}<span class="slot-tag">${tag}</span></div>
    <div class="desk" id="${id}">
      <aside class="d-side">
        <div class="d-brand"><div class="d-logo">仓</div><div><div class="d-brand-name">仓笑</div><div class="d-brand-sub">站长工作台</div></div></div>
        <nav class="d-nav">${nav}</nav>
        <div class="d-side-foot">
          <div class="d-user"><div class="d-avatar">站</div><div><div style="font-size:13px;font-weight:600">王师傅（站长）</div><div style="font-size:12px;color:var(--ink-3)">青山区建设一路店</div></div></div>
          <div class="d-nav-i" style="height:36px;font-size:13px;color:var(--ink-3)">${icon("logout", 16)}<span>退出登录</span></div>
        </div>
      </aside>
      <main class="d-main">${topbar}<div class="d-content">${content}</div></main>
      ${overlay}
    </div></div>`;
}

function mobSlot(id, title, tag, inner, active = 0, barTitle = "") {
  const headTxt = barTitle || title.split(/[·　]/).filter(Boolean).pop().trim();
  const tabs = [["list", "看板"], ["scale", "称重"], ["yuan", "价目"], ["user", "我的"]];
  return `<div class="slot" id="slot-${id}"><div class="slot-cap">${id}　${title.replace(/ · /g, "：")}<span class="slot-tag">${tag}</span></div>
    <div class="mob" id="${id}">
      <div class="mob-top">
        <div style="display:flex;align-items:center;gap:10px">
          <div style="width:36px;height:36px;border-radius:10px;background:var(--surface-soft);display:flex;align-items:center;justify-content:center;color:var(--ink)">${icon("menu", 20)}</div>
          <div style="font-size:17px;font-weight:600">${headTxt}</div>
        </div>
        <div style="width:36px;height:36px;border-radius:10px;background:var(--pine-tint);color:var(--pine);display:flex;align-items:center;justify-content:center">${icon("search", 18)}</div>
      </div>
      <div class="mob-body">${inner}</div>
      <div class="mob-tabbar">${tabs.map(([ic, label], i) => `<div style="display:flex;flex-direction:column;align-items:center;gap:2px;font-size:12px;color:${i === active ? "var(--pine)" : "var(--ink-3)"};font-weight:${i === active ? 600 : 400}">${icon(ic, 20)}<span>${label}</span></div>`).join("")}</div>
    </div></div>`;
}

function initBoard() {
  const params = new URLSearchParams(location.search);
  const only = params.get("only");
  if (only) {
    document.body.classList.add("only-mode");
    const el = document.getElementById("slot-" + only) || document.getElementById(only);
    if (el && el.classList.contains("slot")) el.classList.add("only-show");
  }
  document.fonts.ready.then(() => { window.__READY = true; });
}
window.addEventListener("DOMContentLoaded", initBoard);
