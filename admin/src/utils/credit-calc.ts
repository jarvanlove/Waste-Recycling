/** 赊账还款与混装一口价/拆包金额计算（全整数分运算，与后端 half-up 对齐）。 */

export interface RepayInputCalc {
  valid: boolean;
  error: string;
  amountText: string;
  afterText: string;
}

function cents(raw: string): number | null {
  const t = raw.trim();
  if (!/^\d+(\.\d{1,2})?$/.test(t)) return null;
  return Math.round(Number(t) * 100);
}

export function calcRepayInput(balanceText: string, input: string): RepayInputCalc {
  const balC = Math.max(0, Math.round(Number(balanceText || "0") * 100) || 0);
  const c = cents(input);
  if (c === null) {
    return { valid: false, error: "请输入大于 0、最多两位小数的还款金额", amountText: "0.00", afterText: (balC / 100).toFixed(2) };
  }
  if (c <= 0) {
    return { valid: false, error: "还款金额需大于 0", amountText: (c / 100).toFixed(2), afterText: (balC / 100).toFixed(2) };
  }
  if (c > balC) {
    return { valid: false, error: "还款金额超过当前欠款", amountText: (c / 100).toFixed(2), afterText: "0.00" };
  }
  return {
    valid: true,
    error: "",
    amountText: (c / 100).toFixed(2),
    afterText: ((balC - c) / 100).toFixed(2),
  };
}

export interface MixedAmountsCalc {
  valid: boolean;
  error: string;
  grossText: string;
  discountText: string;
  netText: string;
  refPriceText: string;
  discountCents: number;
}

export function computeMixedAmounts(grossInput: string, discountInput: string, weightInput: string): MixedAmountsCalc {
  const grossC = cents(grossInput);
  const wC = cents(weightInput);
  const grossText = grossC !== null && grossC > 0 ? (grossC / 100).toFixed(2) : "0.00";
  const refPriceText =
    grossC !== null && grossC > 0 && wC !== null && wC > 0
      ? (Math.round((grossC * 100) / wC) / 100).toFixed(2)
      : "0.00";
  if (grossC === null || grossC <= 0) {
    return { valid: false, error: "请填写大于 0 的一口价金额", grossText, discountText: "0.00", netText: "0.00", refPriceText, discountCents: 0 };
  }
  const dc = discountInput.trim() === "" ? 0 : cents(discountInput);
  if (dc === null) {
    return { valid: false, error: "抹零金额最多两位小数", grossText, discountText: "0.00", netText: grossText, refPriceText, discountCents: 0 };
  }
  if (dc > grossC) {
    return { valid: false, error: "抹零金额不能超过一口价金额", grossText, discountText: grossText, netText: "0.00", refPriceText, discountCents: dc };
  }
  return {
    valid: true,
    error: "",
    grossText,
    discountText: (dc / 100).toFixed(2),
    netText: ((grossC - dc) / 100).toFixed(2),
    refPriceText,
    discountCents: dc,
  };
}

export interface SortRowInput {
  categoryId: number | null;
  weight: string;
}

export interface SortPreviewCalc {
  valid: boolean;
  error: string;
  sumText: string;
  afterText: string;
  lossText: string;
}

export function calcSortPreview(remainingWeightText: string, rows: SortRowInput[], closeRemaining: boolean): SortPreviewCalc {
  const remC = Math.max(0, Math.round(Number(remainingWeightText || "0") * 100) || 0);
  let sumC = 0;
  let error = "";
  for (const r of rows) {
    const raw = r.weight.trim();
    if (raw === "") continue;
    const c = cents(raw);
    if (c === null || c <= 0) {
      error = "每行拆出重量需为大于 0、最多两位小数的数字";
      continue;
    }
    sumC += c;
  }
  const effectiveSumC = error ? sumC : sumC;
  const afterC = remC - effectiveSumC;
  if (afterC < 0) error = `拆出重量超过批次剩余可拆重量（超 ${(Math.abs(afterC) / 100).toFixed(2)}kg）`;
  if (!error && rows.some((r) => r.weight.trim() !== "" && r.categoryId === null)) {
    error = "请为每一行选择拆入的真实品类";
  }
  if (!error && sumC === 0) error = "请至少填写一行有效的拆出重量";

  const validClose = closeRemaining && afterC > 0 && afterC <= 50;
  if (closeRemaining && afterC > 50) error = "尾差超过 0.5kg，不可按损耗完结";

  const finalAfterC = validClose ? 0 : Math.max(0, afterC);
  const lossC = validClose ? afterC : 0;
  return {
    valid: !error,
    error,
    sumText: (effectiveSumC / 100).toFixed(2),
    afterText: (finalAfterC / 100).toFixed(2),
    lossText: (lossC / 100).toFixed(2),
  };
}
