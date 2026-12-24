// 下单页纯函数：勾选状态、估重输入校验、明细构建、预估金额、涨跌速览。
// 不依赖 wx，node 可直测；页面负责 setData 与请求。
// 0.12.0 起全程 category_id 为键（名字只作展示/报错文案反查）：同名品类不再串行。
const { addressLine } = require("./mine-view.js");

// picked 是 category_id → qty字符串 的映射（键与 wxml data-id dataset 的 Number 强转一致）
function togglePick(picked, id) {
  const next = Object.assign({}, picked);
  if (next[id] !== undefined) delete next[id];
  else next[id] = "";
  return next;
}

function setQty(picked, id, value) {
  if (value !== "" && !/^\d*\.?\d*$/.test(value)) return picked;
  const next = Object.assign({}, picked);
  next[id] = value;
  return next;
}

function parseQty(value) {
  const n = parseFloat(value);
  return Number.isFinite(n) && n > 0 ? n : null;
}

// picked(id->qty字符串) + priceMap(id->{category_id,category_name,price,unit,pricing_type}) → API items
function buildItems(picked, priceMap, estimatePending) {
  const items = [];
  for (const id of Object.keys(picked)) {
    const qty = parseQty(picked[id]);
    const meta = priceMap[id];
    if (!meta) continue;
    if (meta.pricing_type === "unit") {
      if (qty !== null) items.push({ category_id: meta.category_id, quantity: Math.floor(qty) });
    } else if (qty !== null) {
      items.push({ category_id: meta.category_id, weight: String(qty) });
    } else if (estimatePending) {
      items.push({ category_id: meta.category_id });
    }
  }
  return items;
}

const REF_DEFS = [
  { key: "paper", match: "纸板", label: "报纸箱一捆", qty: "12", qtyLabel: "约 12kg" },
  { key: "bottle", match: "塑料瓶", label: "塑料瓶一袋", qty: "6", qtyLabel: "约 6kg" },
  { key: "ac", match: "空调", label: "旧空调挂机", qty: "1", qtyLabel: "约 1 台" },
];

function buildRefCards(priceMap, picked) {
  const entries = Object.keys(priceMap || {}).map((k) => priceMap[k]).filter(Boolean);
  const out = [];
  for (const def of REF_DEFS) {
    const hit = entries.find((m) => (m.category_name || "").indexOf(def.match) >= 0);
    if (!hit) continue;
    out.push(Object.assign({}, def, {
      category_id: hit.category_id,
      on: String((picked || {})[hit.category_id] || "") === def.qty,
    }));
  }
  return out;
}

// 与服务端一致：单价(分)×数量(百分位)整数运算，行级 half-up 到分，再求和
function lineCents(price, qty) {
  const priceCents = Math.round(Number(price) * 100);
  const qtyH = Math.round(qty * 100);
  const product = priceCents * qtyH; // 单位 1e-4 元
  return Math.floor(product / 100) + (product % 100 >= 50 ? 1 : 0);
}

function lineAmountText(price, qty) {
  return (lineCents(price, qty) / 100).toFixed(2);
}

function estimatedTotal(picked, priceMap) {
  let cents = 0;
  for (const id of Object.keys(picked)) {
    const qty = parseQty(picked[id]);
    const meta = priceMap[id];
    if (qty === null || !meta) continue;
    cents += lineCents(meta.price, qty);
  }
  return (cents / 100).toFixed(2);
}

// 提交前本地闸门：返回错误文案，空串为通过（服务端 422 之前先拦下明显无效输入）
function validateForSubmit(picked, priceMap, estimatePending) {
  for (const id of Object.keys(picked)) {
    const meta = priceMap[id];
    if (!meta) continue;
    const name = meta.category_name;
    const isUnit = meta.pricing_type === "unit";
    const qty = parseQty(picked[id]);
    if (qty === null) {
      if (!isUnit && estimatePending) continue;
      return `请填写「${name}」的${isUnit ? "数量" : "估重"}`;
    }
    if (isUnit && !Number.isInteger(qty)) return `「${name}」按件计价，数量需为整数`;
    if (!isUnit && !/^\d+(\.\d{1,2})?$/.test(String(picked[id]).trim())) return `「${name}」估重最多两位小数`;
  }
  return "";
}

// 涨跌速览：涨幅最大与跌幅最大各一条（原型下单页顶部两行）
function topMovers(items) {
  let up = null;
  let down = null;
  for (const item of items || []) {
    const cur = Number(item.unit_price);
    const prev = item.prev_price === null || item.prev_price === undefined ? NaN : Number(item.prev_price);
    const d = Math.round((cur - prev) * 100) / 100;
    if (!Number.isFinite(d) || d === 0) continue;
    if (d > 0 && (up === null || d > up.d)) up = { item, d };
    if (d < 0 && (down === null || d < down.d)) down = { item, d };
  }
  const out = [];
  for (const entry of [up, down]) {
    if (entry === null) continue;
    out.push({
      category_id: entry.item.category_id,
      category_name: entry.item.category_name,
      chgText: `${entry.d > 0 ? "▲" : "▼"} 较昨日 ${entry.d > 0 ? "+" : "-"}${Math.abs(entry.d).toFixed(2)}`,
      chgUp: entry.d > 0,
    });
  }
  return out;
}

// 上门地址提交闸门：按地址 id 选中（不是数组下标，列表刷新不会改投别条）；
// "其他地址"或选中已失效 → 手输 trim，空则报错要求重选，绝不静默替换。
const MANUAL_ADDRESS = "manual";

function resolveSubmitAddress(addresses, selectedId, manualText) {
  const list = addresses || [];
  if (selectedId !== MANUAL_ADDRESS && selectedId != null) {
    const hit = list.find((a) => a.id === selectedId);
    if (hit) return { address: addressLine(hit) };
  }
  const manual = (manualText || "").trim();
  if (!manual) return { error: "请填写上门地址（含联系人与电话）" };
  return { address: manual };
}

// 新地址簿到达时调和当前选择：手输内容/显式手输选择粘住；已选地址消失 → 转手输要求重选；
// 仅首次加载（prevSel=null）且无手输时默认簿首。
function reconcileAddrSel(addresses, prevSel, manualText) {
  const list = addresses || [];
  if (prevSel === MANUAL_ADDRESS) return MANUAL_ADDRESS;
  if ((manualText || "").trim()) return MANUAL_ADDRESS;
  if (prevSel == null) return list.length ? list[0].id : MANUAL_ADDRESS;
  return list.some((a) => a.id === prevSel) ? prevSel : MANUAL_ADDRESS;
}

// 问一问草稿预填：按 category_id 命中（名字仅作展示）。
// 入参校验从严（0.12.0 审查修复）：id 须有限正整数、须命中目录自有项（防 "constructor"
// 等继承属性与数组强转键注入）、quantity 须有限正数（防 "2kg" 前缀解析混过按件校验）。
// 草稿 id 不在价目（价目已换）→ 原样不预填；旧版脏 storage 无 id → 静默丢弃，同语义
function applyPrefill(picked, prefill, priceMap) {
  if (!prefill) return picked;
  const id = prefill.category_id;
  if (!Number.isInteger(id) || id <= 0) return picked;
  if (!Object.prototype.hasOwnProperty.call(priceMap, id)) return picked;
  const qty = Number(prefill.quantity);
  if (!Number.isFinite(qty) || qty <= 0) return picked;
  const next = Object.assign({}, picked);
  next[id] = String(qty);
  return next;
}


// ================= 刀 3（0.23.0）：结构化时段、步进、粘贴拆地址、预约校验 =================

// 与后端 server/app/constants.py ALLOWED_SLOTS 严格一致（en dash –，开始时间须严格晚于当前时间）
const SLOT_DEFS = [
  { label: "09:00–12:00", tag: "上午", startHour: 9 },
  { label: "14:00–17:00", tag: "下午", startHour: 14 },
  { label: "18:00–20:00", tag: "晚上", startHour: 18 },
];

function pad2(n) {
  return String(n).padStart(2, "0");
}

function localIsoDate(d) {
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}

// 每次 dir=+1/-1 步进：按重 ±0.5kg、按件 ±1；空值首次点 + 落步长，最小保持步长不归零
function stepQty(picked, id, dir, isUnit) {
  const step = isUnit ? 1 : 0.5;
  const cur = parseFloat((picked || {})[id]);
  const base = Number.isFinite(cur) && cur > 0 ? cur : 0;
  let next = base === 0 ? step : Math.round((base + dir * step) * 100) / 100;
  if (next < step) next = step;
  return Object.assign({}, picked || {}, { [id]: String(next) });
}

// 今天/明天/后天 三档日期（本地时区 YYYY-MM-DD）
function buildDateOptions(now) {
  const base = now instanceof Date ? now : new Date();
  const labels = ["今天", "明天", "后天"];
  const out = [];
  for (let i = 0; i < 3; i += 1) {
    const d = new Date(base.getFullYear(), base.getMonth(), base.getDate() + i);
    out.push({ date: localIsoDate(d), label: labels[i], subLabel: `${d.getMonth() + 1}月${d.getDate()}日` });
  }
  return out;
}

function slotStartTime(dateStr, startHour) {
  const parts = String(dateStr || "").split("-").map(Number);
  if (parts.length !== 3 || parts.some((n) => !Number.isFinite(n))) return null;
  return new Date(parts[0], parts[1] - 1, parts[2], startHour, 0, 0);
}

function buildSlotsForDate(dateStr, now) {
  const ref = now instanceof Date ? now : new Date();
  return SLOT_DEFS.map((s) => {
    const start = slotStartTime(dateStr, s.startHour);
    const available = !!start && start.getTime() > ref.getTime();
    return { label: s.label, tag: s.tag, available, subText: `${s.tag}　${available ? "可约" : "已过"}` };
  });
}

// 默认选中第一个还有可约时段的日期与首个可约时段（已过时段绝不默认选中）
function defaultBookingSelection(now) {
  const ref = now instanceof Date ? now : new Date();
  const dates = buildDateOptions(ref);
  for (let i = 0; i < dates.length; i += 1) {
    const avail = buildSlotsForDate(dates[i].date, ref).find((s) => s.available);
    if (avail) return { dateIndex: i, slotDate: dates[i].date, timeSlot: avail.label };
  }
  return { dateIndex: 2, slotDate: dates[2].date, timeSlot: SLOT_DEFS[0].label };
}

const _ADDR_KW = /[省市县区镇乡村街路巷弄号栋幢单元室楼层座园苑小区大厦广场]/;

function _looksLikeName(token) {
  if (!token) return false;
  if (token.length < 2 || token.length > 5) return false;
  if (/^\d+$/.test(token)) return false;
  return !_ADDR_KW.test(token);
}

// 把微信里复制的整段地址拆成 详细地址 + 姓名 + 手机号（兼容 138 5712 8890 / 138-0000-1234 分组写法）
function parsePastedAddress(raw) {
  const src = String(raw || "").replace(/[\u00a0\u3000]/g, " ").trim();
  if (!src) return { text: "", contact_name: "", phone: "" };
  // 匹配 1 开头、允许空格/连字符分组的 11 位手机号，且前后不是数字
  const m = /(^|[^\d])(1(?:[\s-]?\d){10})(?![\d-])/.exec(src);
  let phone = "";
  let before = src;
  let after = "";
  if (m) {
    const candidate = m[2].replace(/[\s-]/g, "");
    if (/^1\d{10}$/.test(candidate)) {
      phone = candidate;
      const full = m[0];
      const startIdx = m.index + m[1].length;
      before = src.slice(0, startIdx);
      after = src.slice(startIdx + (full.length - m[1].length));
    }
  }
  const splitTokens = (s) => s.split(/[\s,，;；。/\\|·—:：()（）-]+/).filter(Boolean);
  const bTokens = splitTokens(before);
  const aTokens = splitTokens(after);
  let contact_name = "";
  const candidates = [
    [bTokens, bTokens.length - 1],
    [aTokens, 0],
    [bTokens, 0],
    [aTokens, aTokens.length - 1],
  ];
  for (const [arr, idx] of candidates) {
    if (arr.length && idx >= 0 && _looksLikeName(arr[idx])) {
      contact_name = arr.splice(idx, 1)[0];
      break;
    }
  }
  const text = bTokens.concat(aTokens).join(" ").replace(/\s+/g, " ").trim();
  return { text, contact_name, phone };
}

// 地址簿条目 → 表单字段：新版 contact_name/phone 优先，旧 contact 单串兜底拆解
function addressFieldsFromBook(addr) {
  const a = addr || {};
  let contact_name = a.contact_name || "";
  let phone = a.phone || "";
  if ((!contact_name || !phone) && a.contact) {
    const fallback = parsePastedAddress(a.contact);
    if (!phone && fallback.phone) phone = fallback.phone;
    if (!contact_name && fallback.contact_name) contact_name = fallback.contact_name;
  }
  return { text: a.text || "", contact_name, phone };
}

// 上门提交前校验：返回 { field, message } 或 null（field 用于高亮与滚动定位）
function validateBookingForm(formData, now) {
  const f = formData || {};
  if (f.mode === "home") {
    if (!(f.address || "").trim()) return { field: "address", message: "请填写详细上门地址（小区楼栋门牌）" };
    if (!/^1\d{10}$/.test(f.contact_phone || "")) {
      return { field: "contact_phone", message: "请填写 11 位手机号，方便师傅上门前联系您" };
    }
    if (!f.slot_date || !f.time_slot) return { field: "time_slot", message: "请选择预约日期与上门时段" };
    const def = SLOT_DEFS.find((s) => s.label === f.time_slot);
    if (!def) return { field: "time_slot", message: "预约时段请选 09:00–12:00、14:00–17:00 或 18:00–20:00" };
    const start = slotStartTime(f.slot_date, def.startHour);
    const ref = now instanceof Date ? now : new Date();
    if (!start || start.getTime() <= ref.getTime()) return { field: "time_slot", message: "该时段已过，请选择其他时间" };
  }
  if ((f.remark || "").length > 200) return { field: "remark", message: "备注最多 200 字" };
  return null;
}

// 手机号展示分组 3-4-4（仅显示，不写入 payload）
function formatPhoneDisplay(phone) {
  const p = String(phone || "").trim();
  return /^1\d{10}$/.test(p) ? `${p.slice(0, 3)} ${p.slice(3, 7)} ${p.slice(7)}` : p;
}

module.exports = { togglePick, setQty, buildItems, buildRefCards, estimatedTotal, topMovers, lineAmountText, validateForSubmit, resolveSubmitAddress, reconcileAddrSel, applyPrefill, MANUAL_ADDRESS, SLOT_DEFS, stepQty, buildDateOptions, buildSlotsForDate, defaultBookingSelection, parsePastedAddress, addressFieldsFromBook, validateBookingForm, formatPhoneDisplay };

