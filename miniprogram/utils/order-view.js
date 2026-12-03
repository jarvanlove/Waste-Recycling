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
  return STATUS_META[status] || { label: status, cls: "st-done" };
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
      : `${it.category_name} ${trimWeight(it.weight)}kg`))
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

const SETTLE_METHOD_TEXT = { wechat_transfer: "微信转账", cash: "现金" };

function settleMethodText(method) {
  return SETTLE_METHOD_TEXT[method] || "";
}

module.exports = { statusMeta, summaryLine, methodLine, groupByStatus, timeText, amountView, settleMethodText };
