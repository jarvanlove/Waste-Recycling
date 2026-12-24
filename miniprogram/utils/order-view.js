// 订单视图纯函数：状态映射、摘要行、方式行、按状态分组、时间格式。
// 不依赖 wx，node 可直测。

const STATUS_META = {
  pending: { label: "待接单", cls: "st-pending" },
  accepted: { label: "已接单", cls: "st-accepted" },
  done: { label: "已完成", cls: "st-done" },
  cancelled: { label: "已取消", cls: "st-cancelled" },
};

const STATUS_ORDER = ["pending", "accepted", "done", "cancelled"];

function statusMeta(status) {
  return STATUS_META[status] || { label: "处理中", cls: "st-pending" };
}

// 估重去尾零："12.50" → "12.5"，"3.00" → "3"
function trimWeight(weight) {
  const n = Number(weight);
  return Number.isFinite(n) ? String(n) : String(weight);
}

function summaryLine(order) {
  return (order.items || [])
    .map((it) => (it.pricing_type === "unit"
      ? `${it.category_name} ×${it.quantity}`
      : (it.weight == null ? `${it.category_name} 待称` : `${it.category_name} ${trimWeight(it.weight)}kg`)))
    .join("、");
}

function methodLine(order, siteName) {
  return order.type === "pickup" ? `上门收 · ${order.time_slot}` : `送到站 · ${siteName}`;
}

function timeText(iso) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const pad = (n) => String(n).padStart(2, "0");
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

// 按状态分组：固定顺序，空组跳过
function groupByStatus(orders) {
  const byStatus = {};
  for (const order of orders || []) {
    (byStatus[order.status] = byStatus[order.status] || []).push(order);
  }
  return STATUS_ORDER
    .filter((status) => byStatus[status])
    .map((status) => Object.assign({ status, orders: byStatus[status] }, STATUS_META[status]));
}

// 金额视图：有结算记录显示实付，否则预估（快照金额不冒充实付）
function amountView(order) {
  if (order && order.settled_amount) {
    return { label: "实付", value: order.settled_amount };
  }
  return { label: "预估", value: order ? order.total_estimated : "" };
}

const SETTLE_METHOD_TEXT = { wechat_transfer: "微信转账", cash: "现金", credit: "赊账挂账" };

function settleMethodText(method) {
  return SETTLE_METHOD_TEXT[method] || "";
}


// ================= 刀 3（0.23.0）Golden m6/m7/m8 视图扩展 =================

function statusBadgeCls(status) {
  return { pending: "badge badge-ochre", accepted: "badge badge-solid", done: "badge badge-p", cancelled: "badge badge-gray" }[status] || "badge badge-gray";
}

function typeLabel(order) {
  return order && order.type === "pickup" ? "上门收" : order && order.type === "walkin" ? "散客单" : "送到站";
}

function _pad2(n) { return String(n).padStart(2, "0"); }

function _relAndMd(slotDate, now) {
  const ref = now instanceof Date ? now : new Date();
  const m = String(slotDate || "").match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!m) return null;
  const target = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  const base = new Date(ref.getFullYear(), ref.getMonth(), ref.getDate());
  const diff = Math.round((target - base) / 86400000);
  const rel = diff === 0 ? "今天" : diff === 1 ? "明天" : diff === 2 ? "后天" : null;
  const md = `${Number(m[2])}月${Number(m[3])}日`;
  return { rel, md };
}

function bookingLine(order, now) {
  if (order && order.type === "pickup") {
    const info = _relAndMd(order.slot_date, now);
    if (info) return `${info.rel || info.md} ${order.time_slot || ""} 上门`.replace(/\s+/g, " ").trim();
    return `上门收 · ${order.time_slot || "待约时间"}`;
  }
  return "送到站 · 到站报核销码或手机尾号";
}

function detailHeroLine(order, now) {
  if (!order) return "";
  if (order.type === "pickup") {
    const info = _relAndMd(order.slot_date, now);
    if (info) return `预约${info.rel ? `${info.rel} ${info.md}` : info.md} ${order.time_slot || ""} 上门`;
    return `预约 ${order.time_slot || "待约时间"} 上门`;
  }
  return "送到站 · 到站报核销码或手机尾号";
}

function summaryRich(order) {
  return ((order && order.items) || []).map((it) => {
    const unit = it.unit || (it.pricing_type === "unit" ? "台" : "kg");
    return it.pricing_type === "unit"
      ? `${it.category_name} × ${it.quantity}${unit}`
      : (it.weight == null ? `${it.category_name} 待称` : `${it.category_name} ${trimWeight(it.weight)}${unit}`);
  }).join("、");
}

function _money2(v) {
  const n = Number(v);
  return Number.isFinite(n) ? n.toFixed(2) : String(v);
}

// 数量说明：12.5kg × ¥0.80/kg、1台 × ¥150.00/台（恰好一个乘号，单位用服务端下发 unit）
function qtyDetailText(item) {
  const unit = (item && item.unit) || (item && item.pricing_type === "unit" ? "台" : "kg");
  if (item.pricing_type !== "unit" && item.weight == null) return "待称";
  const qty = item.pricing_type === "unit" ? item.quantity : trimWeight(item.weight);
  return `${qty}${unit} × ¥${_money2(item.unit_price)}/${unit}`;
}

function phoneTail(phone) {
  const digits = String(phone || "").replace(/\D/g, "");
  return digits.length >= 4 ? digits.slice(-4) : "";
}

function vcodeList(code) {
  const s = String(code || "");
  return /^\d{6}$/.test(s) ? s.split("") : [];
}

function buildTimeline(order) {
  const created = { label: "提交订单", time: timeText(order.created_at), done: true };
  if (order.status === "cancelled") {
    return [created, { label: "订单已取消", time: order.cancelled_at ? timeText(order.cancelled_at) : "", done: true }];
  }
  const isDrop = order.type === "dropoff";
  const label2 = isDrop ? "到站确认" : "站长已接单";
  const done2 = order.status === "accepted" || order.status === "done";
  const label3 = isDrop ? "称重结算" : "上门称重结算";
  const done3 = order.status === "done";
  return [
    created,
    { label: label2, time: order.accepted_at ? timeText(order.accepted_at) : (done2 ? "" : "待站长处理"), done: done2 },
    { label: label3, time: order.done_at ? timeText(order.done_at) : (order.time_slot ? `预计 ${order.time_slot}` : "待称重结算"), done: done3 },
  ];
}

function discountAmountText(order) {
  const n = Number(order && order.discount_amount);
  return Number.isFinite(n) && n > 0 ? `-¥${n.toFixed(2)}` : "";
}

module.exports = { statusMeta, summaryLine, methodLine, groupByStatus, timeText, amountView, settleMethodText, statusBadgeCls, typeLabel, bookingLine, detailHeroLine, summaryRich, qtyDetailText, phoneTail, vcodeList, buildTimeline, discountAmountText };

