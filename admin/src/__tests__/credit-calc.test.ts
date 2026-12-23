import { describe, expect, it } from "vitest";
import { calcRepayInput, calcSortPreview, computeMixedAmounts } from "../utils/credit-calc";

describe("credit-calc 刀5金额与拆包纯计算", () => {
  it("calcRepayInput validates range, decimals and computes remaining balance", () => {
    expect(calcRepayInput("20.00", "8.50")).toMatchObject({ valid: true, amountText: "8.50", afterText: "11.50" });
    expect(calcRepayInput("20.00", "20.00").afterText).toBe("0.00");
    expect(calcRepayInput("20.00", "20.01")).toMatchObject({ valid: false, error: "还款金额超过当前欠款" });
    expect(calcRepayInput("20.00", "0").valid).toBe(false);
    expect(calcRepayInput("20.00", "abc").valid).toBe(false);
    expect(calcRepayInput("20.00", "1.234").valid).toBe(false);
  });

  it("computeMixedAmounts keeps exact gross/net without reverse multiplication drift", () => {
    const r = computeMixedAmounts("66.66", "0.66", "20");
    expect(r.valid).toBe(true);
    expect(r.grossText).toBe("66.66");
    expect(r.netText).toBe("66.00");
    expect(r.discountCents).toBe(66);
    expect(r.refPriceText).toBe("3.33");
    expect(computeMixedAmounts("66.66", "70", "20").valid).toBe(false);
    expect(computeMixedAmounts("", "0", "20").valid).toBe(false);
  });

  it("calcSortPreview enforces remaining stock and <=0.5kg tail loss close", () => {
    const row = (w: string) => [{ categoryId: 1, weight: w }];
    expect(calcSortPreview("20.00", row("12"), false)).toMatchObject({ valid: true, sumText: "12.00", afterText: "8.00" });
    expect(calcSortPreview("20.00", row("20.01"), false).valid).toBe(false);
    // 尾差 0.3kg 可损耗完结
    expect(calcSortPreview("10.00", row("9.7"), true)).toMatchObject({ valid: true, afterText: "0.00", lossText: "0.30" });
    // 尾差 0.6kg 超 0.5 不可完结
    expect(calcSortPreview("10.00", row("9.4"), true).valid).toBe(false);
    // 未选品类拦截
    expect(calcSortPreview("10.00", [{ categoryId: null, weight: "5" }], false).valid).toBe(false);
  });
});
