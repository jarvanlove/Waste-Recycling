import { describe, expect, it } from "vitest";
import { computeBillAmounts, roundDiscountChip, stepQty } from "../utils/desk-calc";

describe("称重台计量步进与抹零计算", () => {
  it("stepQty steps by delta and clamps to non-negative", () => {
    expect(stepQty("", 0.5, "weight")).toBe("0.50");
    expect(stepQty("12.40", -1, "weight")).toBe("11.40");
    expect(stepQty("0.2", -0.5, "weight")).toBe("0");
    expect(stepQty("1", 1, "unit")).toBe("2");
    expect(stepQty("abc", 0.5, "weight")).toBe("0.50");
  });

  it("roundDiscountChip covers whole-yuan rounding, fixed 0.5 / 1 and override semantics", () => {
    expect(roundDiscountChip("16.32", "integer")).toBe("0.32");
    expect(roundDiscountChip("16.00", "integer")).toBe("0.00");
    expect(roundDiscountChip("16.32", "0.5")).toBe("0.50");
    expect(roundDiscountChip("16.32", "1")).toBe("1.00");
    // 小于固定抹零额时封顶不扣成负数
    expect(roundDiscountChip("0.30", "1")).toBe("0.30");
  });

  it("computeBillAmounts computes gross/discount/net in integer cents and validates discount bounds", () => {
    const lines = [{ amount: "9.92" }, { amount: "6.40" }]; // 16.32
    expect(computeBillAmounts(lines, "")).toMatchObject({
      valid: true, grossText: "16.32", discountText: "0.00", netText: "16.32", discountCents: 0,
    });
    const d = computeBillAmounts(lines, "0.32");
    expect(d.valid).toBe(true);
    expect(d.discountCents).toBe(32);
    expect(d.netText).toBe("16.00");
    for (const bad of ["-0.1", "16.33", "abc", "0.123"]) {
      expect(computeBillAmounts(lines, bad).valid).toBe(false);
    }
    expect(computeBillAmounts(lines, "16.32").netText).toBe("0.00");
  });
});
