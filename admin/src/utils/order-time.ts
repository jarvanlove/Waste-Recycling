const RANGE_RE = /(\d{1,2}):(\d{2})\s*[–-]\s*(\d{1,2}):(\d{2})/;

function pad2(n: number): string {
  return String(n).padStart(2, "0");
}

function localIsoDate(d: Date): string {
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}

/** 从订单的 slot_date / time_slot（含旧文案「明天上午 9:00–12:00」）解析预约日期与时段文字。 */
export function resolveSlotDate(
  order: { slot_date?: string | null; time_slot?: string | null },
  now: Date = new Date(),
): { date: Date | null; timeText: string } {
  const ts = (order.time_slot || "").trim();
  if (order.slot_date && /^\d{4}-\d{2}-\d{2}$/.test(order.slot_date)) {
    const d = new Date(`${order.slot_date}T00:00:00`);
    if (!Number.isNaN(d.getTime())) return { date: d, timeText: extractRange(ts) || ts };
  }
  const today0 = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  let offset: number | null = null;
  if (ts.includes("后天")) offset = 2;
  else if (ts.includes("明天")) offset = 1;
  else if (ts.includes("今天") || ts.includes("今日")) offset = 0;
  if (offset !== null) {
    const d = new Date(today0.getTime() + offset * 86400000);
    return { date: d, timeText: extractRange(ts) || ts };
  }
  return { date: null, timeText: extractRange(ts) || ts };
}

function extractRange(text: string): string {
  const m = RANGE_RE.exec(text);
  if (!m) return "";
  return `${pad2(Number(m[1]))}:${m[2]}–${pad2(Number(m[3]))}:${m[4]}`;
}

export function slotLabel(
  order: { slot_date?: string | null; time_slot?: string | null },
  now: Date = new Date(),
): string {
  const { date, timeText } = resolveSlotDate(order, now);
  if (!order.slot_date && order.time_slot && order.time_slot.trim()) return order.time_slot.trim();
  if (!date && !timeText) return "未约时段";
  if (!date) return timeText;
  const today0 = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const diffDays = Math.round((date.getTime() - today0) / 86400000);
  const dayPart =
    diffDays === 0 ? "今天" :
    diffDays === 1 ? "明天" :
    diffDays === 2 ? "后天" :
    `${date.getMonth() + 1}月${date.getDate()}日`;
  return timeText ? `${dayPart} ${timeText}` : dayPart;
}

export function overdueInfo(
  order: { status: string; slot_date?: string | null; time_slot?: string | null },
  now: Date = new Date(),
): { overdue: true; text: string; endMs: number } | null {
  if (order.status === "done" || order.status === "cancelled") return null;
  const { date, timeText } = resolveSlotDate(order, now);
  if (!date) return null;
  const m = RANGE_RE.exec(timeText) || RANGE_RE.exec(order.time_slot || "");
  if (!m) return null;
  const end = new Date(date.getFullYear(), date.getMonth(), date.getDate(), Number(m[3]), Number(m[4]), 0);
  const diffMin = Math.floor((now.getTime() - end.getTime()) / 60000);
  if (diffMin <= 0) return null;
  let text: string;
  if (diffMin >= 1440) {
    text = `已逾期 ${Math.floor(diffMin / 1440)} 天`;
  } else if (diffMin >= 60) {
    const h = Math.floor(diffMin / 60);
    const r = diffMin % 60;
    text = r > 0 ? `已逾期 ${h}小时${r}分` : `已逾期 ${h}小时`;
  } else {
    text = `已逾期 ${diffMin}分钟`;
  }
  return { overdue: true, text, endMs: end.getTime() };
}

export { localIsoDate };

export const SLOT_OPTIONS = [
  { label: "09:00–12:00", tag: "上午", startHour: 9 },
  { label: "14:00–17:00", tag: "下午", startHour: 14 },
  { label: "18:00–20:00", tag: "晚上", startHour: 18 },
];

export function isValidIsoDate(s: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
  const d = new Date(`${s}T00:00:00`);
  return !Number.isNaN(d.getTime()) && localIsoDate(d) === s;
}

export function isSlotExpired(dateIso: string, slotLabelText: string, now: Date = new Date()): boolean {
  const opt = SLOT_OPTIONS.find((o) => o.label === slotLabelText);
  if (!isValidIsoDate(dateIso) || !opt) return true;
  const start = new Date(`${dateIso}T00:00:00`);
  start.setHours(opt.startHour, 0, 0, 0);
  return start.getTime() <= now.getTime();
}
