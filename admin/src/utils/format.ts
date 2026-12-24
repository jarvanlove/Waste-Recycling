export function fmt2(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = Number(value);
  return Number.isFinite(n) ? n.toFixed(2) : "—";
}

export function fmtPhone(phone: string | null | undefined): string {
  if (!phone) return "";
  const t = phone.trim();
  if (/^1\d{10}$/.test(t)) return `${t.slice(0, 3)} ${t.slice(3, 7)} ${t.slice(7)}`;
  return t;
}

export function shortOrderNo(orderNo: string): string {
  if (!orderNo) return "—";
  if (orderNo.length <= 8) return orderNo;
  const prefix = /^[A-Za-z]+/.exec(orderNo)?.[0] || orderNo.slice(0, 2);
  return `${prefix}…${orderNo.slice(-4)}`;
}

export function methodLabel(method: string | null | undefined): string {
  if (method === "wechat_transfer") return "微信转账";
  if (method === "cash") return "现金";
  if (method === "credit") return "赊账挂账";
  return method ? "线下结算" : "";
}

export function orderTypeLabel(type: string): string {
  if (type === "pickup") return "上门收";
  if (type === "dropoff") return "送到站";
  return "散客";
}
