/** 称重台计量步进与抹零金额计算（全整数分运算，与后端 half-up 对齐）。 */

export function stepQty(current: string, delta: number, pricingType: "weight" | "unit"): string {
  const cur = parseFloat(current);
  const base = Number.isFinite(cur) ? cur : 0;
  const next = Math.round((base + delta) * 100) / 100;
  if (next <= 0) return "0";
  if (pricingType === "unit") return String(Math.round(next));
  return next.toFixed(2);
}

export function roundDiscountChip(grossText: string, kind: "integer" | "0.5" | "1"): string {
  const grossCents = Math.round(Number(grossText) * 100) || 0;
  if (kind === "integer") {
    const rem = ((grossCents % 100) + 100) % 100;
    return (rem / 100).toFixed(2);
  }
  const chipCents = kind === "0.5" ? 50 : 100;
  return (Math.min(chipCents, grossCents) / 100).toFixed(2);
}

export interface BillAmounts {
  valid: boolean;
  error?: string;
  grossText: string;
  discountText: string; // 规范化后的优惠金额两位小数（仅 valid 时有意义）
  netText: string;
  discountCents: number;
  grossCents: number;
  netCents: number;
}

export function computeBillAmounts(lines: { amount: string }[], discountInput: string): BillAmounts {
  const grossCents = lines.reduce((s, l) => s + Math.round(Number(l.amount) * 100), 0);
  const grossText = (grossCents / 100).toFixed(2);
  const raw = discountInput.trim();
  let discountCents = 0;
  if (raw !== "") {
    if (!/^\d+(\.\d{1,2})?$/.test(raw)) {
      return {
        valid: false, error: "优惠金额需为大于等于 0、最多两位小数的数字",
        grossText, discountText: "0.00", netText: grossText, discountCents: 0, grossCents, netCents: grossCents,
      };
    }
    discountCents = Math.round(Number(raw) * 100);
    if (discountCents > grossCents) {
      return {
        valid: false, error: "优惠金额不能超过明细原价",
        grossText, discountText: grossText, netText: "0.00", discountCents: grossCents, grossCents, netCents: 0,
      };
    }
  }
  const netCents = grossCents - discountCents;
  return {
    valid: true,
    grossText,
    discountText: (discountCents / 100).toFixed(2),
    netText: (netCents / 100).toFixed(2),
    discountCents,
    grossCents,
    netCents,
  };
}
