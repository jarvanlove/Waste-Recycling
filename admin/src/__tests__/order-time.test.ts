import { describe, expect, it } from "vitest";
import { fmt2, fmtPhone, methodLabel, shortOrderNo } from "../utils/format";
import { overdueInfo, slotLabel } from "../utils/order-time";

describe("管理端通用格式化与时段/逾期纯函数", () => {
  it("fmtPhone groups 11-digit mobile into 3-4-4 and keeps other strings intact", () => {
    expect(fmtPhone("13857128890")).toBe("138 5712 8890");
    expect(fmtPhone("")).toBe("");
    expect(fmtPhone("0571-123456")).toBe("0571-123456");
  });

  it("fmt2 always formats two decimals and shortOrderNo abbreviates long order numbers", () => {
    expect(fmt2("150")).toBe("150.00");
    expect(fmt2("0.8")).toBe("0.80");
    expect(shortOrderNo("CX202612230128")).toBe("CX…0128");
  });

  it("methodLabel maps settlement methods", () => {
    expect(methodLabel("wechat_transfer")).toBe("微信转账");
    expect(methodLabel("cash")).toBe("现金");
    expect(methodLabel("credit")).toBe("赊账挂账");
    expect(methodLabel(null)).toBe("");
  });

  it("slotLabel handles slot_date, legacy text and empty slot without dangling 预约", () => {
    const now = new Date(2026, 11, 23, 10, 0, 0);
    expect(slotLabel({ slot_date: "2026-12-23", time_slot: "14:00–17:00" }, now)).toBe("今天 14:00–17:00");
    expect(slotLabel({ slot_date: "2026-12-24", time_slot: "09:00–12:00" }, now)).toBe("明天 09:00–12:00");
    expect(slotLabel({ slot_date: "2026-12-25", time_slot: "18:00–20:00" }, now)).toBe("后天 18:00–20:00");
    expect(slotLabel({ slot_date: "2026-12-28", time_slot: "09:00–12:00" }, now)).toBe("12月28日 09:00–12:00");
    expect(slotLabel({ slot_date: null, time_slot: "今天下午 14:00–17:00" }, now)).toBe("今天下午 14:00–17:00");
    expect(slotLabel({ slot_date: null, time_slot: null }, now)).toBe("未约时段");
  });

  it("overdueInfo flags overdue unfinished orders and ignores future/done/unscheduled ones", () => {
    const now = new Date(2026, 11, 23, 13, 20, 0); // 今天 13:20，09:00–12:00 已超 1小时20分
    const o = overdueInfo({ status: "pending", slot_date: "2026-12-23", time_slot: "09:00–12:00" }, now);
    expect(o?.overdue).toBe(true);
    expect(o?.text).toBe("已逾期 1小时20分");
    // 跨天逾期显示天数
    expect(overdueInfo({ status: "accepted", slot_date: "2026-12-21", time_slot: "14:00–17:00" }, now)?.text).toContain("已逾期");
    expect(overdueInfo({ status: "pending", slot_date: "2026-12-23", time_slot: "14:00–17:00" }, now)).toBeNull();
    expect(overdueInfo({ status: "done", slot_date: "2026-12-23", time_slot: "09:00–12:00" }, now)).toBeNull();
    expect(overdueInfo({ status: "pending", slot_date: null, time_slot: null }, now)).toBeNull();
  });
});
