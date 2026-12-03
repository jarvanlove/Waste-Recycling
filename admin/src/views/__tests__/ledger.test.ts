import { flushPromises, mount } from "@vue/test-utils";
import ElementPlus from "element-plus";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const LEDGER = vi.hoisted(() => ({
  today_expense: "261.00",
  today_income: "1850.00",
  month_net: "2837.40",
  rows: [
    { created_at: "2026-12-03T16:30:00", kind: "income", memo: "卖给下游打包站（黄板纸 1.2 吨）", amount: "1850.00", method: "wechat_transfer" },
    { created_at: "2026-12-03T14:20:00", kind: "expense", memo: "黄板纸 15.5kg · 翠湖苑 3 栋", amount: "18.60", method: "wechat_transfer" },
    { created_at: "2026-12-02T17:10:00", kind: "income", memo: "卖给下游打包站（杂塑 0.4 吨）", amount: "620.00", method: "cash" },
    { created_at: "2026-11-28T15:44:00", kind: "expense", memo: "紫铜 1.4kg · 翠湖苑 6 栋", amount: "96.20", method: "cash" },
  ],
  week: [
    { label: "周一", expense: "320.00", income: "0.00" },
    { label: "周二", expense: "180.00", income: "620.00" },
    { label: "今天", expense: "261.00", income: "1850.00" },
  ],
}));

vi.mock("../../api/ledger", () => ({
  fetchLedger: vi.fn().mockResolvedValue(LEDGER),
  createSale: vi.fn().mockResolvedValue({
    id: 9, amount: "500.00", memo: "卖给打包站", method: "cash", created_at: "2026-12-03T18:00:00",
  }),
}));

import { createSale, fetchLedger } from "../../api/ledger";
import LedgerView from "../LedgerView.vue";

function mountView() {
  return mount(LedgerView, { global: { plugins: [ElementPlus] } });
}

describe("LedgerView 原型结构", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-03T18:00:00"));
    (fetchLedger as ReturnType<typeof vi.fn>).mockResolvedValue(LEDGER);
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("renders sum cells, flow table and method labels per prototype", async () => {
    const wrapper = mountView();
    await flushPromises();
    const text = wrapper.text();
    expect(text).toContain("流水账");
    expect(text).toContain("今日收货支出");
    expect(text).toContain("今日卖货收入");
    expect(text).toContain("本月净额");
    expect(text).toContain("2,837.40");
    // 表头五列
    for (const h of ["时间", "类型", "摘要", "金额", "结算方式"]) expect(text).toContain(h);
    // 行：类型中文、金额 ±¥ 千分位、方式中文
    expect(text).toContain("卖货收入");
    expect(text).toContain("收货付款");
    expect(text).toContain("+¥ 1,850.00");
    expect(text).toContain("-¥ 18.60");
    expect(text).toContain("微信转账");
    expect(text).toContain("现金");
    expect(text).toContain("卖给下游打包站（黄板纸 1.2 吨）");
  });

  it("formats time column as 今天/昨天/M月D日", async () => {
    const wrapper = mountView();
    await flushPromises();
    const text = wrapper.text();
    expect(text).toContain("今天 16:30");
    expect(text).toContain("昨天 17:10");
    expect(text).toContain("11月28日 15:44");
  });

  it("renders week chart with two bars per day and legend", async () => {
    const wrapper = mountView();
    await flushPromises();
    expect(wrapper.text()).toContain("本周收支");
    expect(wrapper.text()).toContain("收货支出");
    const rects = wrapper.findAll("svg rect");
    expect(rects.length).toBe(LEDGER.week.length * 2);
    // 双零天不渲染负高度：所有 rect 高度 >= 0
    for (const r of rects) expect(Number(r.attributes("height"))).toBeGreaterThanOrEqual(0);
  });

  it("records a sale through the modal and refetches the ledger", async () => {
    const wrapper = mountView();
    await flushPromises();
    const openBtn = wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"));
    expect(openBtn, "须有卖货登记入口（有意差异：原型为静态数据）").toBeTruthy();
    await openBtn!.trigger("click");
    expect(wrapper.text()).toContain("摘要");

    await wrapper.find(".sale-amount-input").setValue("500");
    await wrapper.find(".sale-memo-input").setValue("卖给打包站");
    const confirmBtn = wrapper.findAll("button").find((b) => b.text() === "确认入账");
    await confirmBtn!.trigger("click");
    await flushPromises();
    expect(createSale).toHaveBeenCalledWith({
      amount: "500.00",
      memo: "卖给打包站",
      method: "wechat_transfer",
    });
    expect(fetchLedger).toHaveBeenCalledTimes(2); // 初始 + 入账后刷新
  });

  it("rejects empty amount or memo without calling the API", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"))!.trigger("click");
    const confirmBtn = wrapper.findAll("button").find((b) => b.text() === "确认入账");
    await confirmBtn!.trigger("click");
    await flushPromises();
    expect(createSale).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain("请填写金额");

    await wrapper.find(".sale-amount-input").setValue("10");
    await confirmBtn!.trigger("click");
    await flushPromises();
    expect(createSale).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain("请填写摘要");
  });

  it("rejects an amount with more than two decimals before float conversion", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"))!.trigger("click");
    await wrapper.find(".sale-amount-input").setValue("99999999.990000001");
    await wrapper.find(".sale-memo-input").setValue("卖货");
    await wrapper.findAll("button").find((b) => b.text() === "确认入账")!.trigger("click");
    await flushPromises();
    expect(createSale).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain("金额最多两位小数");
  });

  it("shows paid notice even when the post-sale refresh fails", async () => {
    (fetchLedger as ReturnType<typeof vi.fn>)
      .mockResolvedValueOnce(LEDGER)
      .mockRejectedValueOnce(new Error("boom"));
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"))!.trigger("click");
    await wrapper.find(".sale-amount-input").setValue("500");
    await wrapper.find(".sale-memo-input").setValue("卖给打包站");
    await wrapper.findAll("button").find((b) => b.text() === "确认入账")!.trigger("click");
    await flushPromises();
    expect(createSale).toHaveBeenCalled();
    expect(wrapper.text()).toContain("已入账"); // 入账回执不依赖刷新成功
    expect(wrapper.text()).toContain("刷新失败"); // 页级可见错误，不是写进已关闭弹窗
    expect(wrapper.find(".modal").exists()).toBe(false);
  });

  it("ignores a stale ledger response that resolves after a newer one", async () => {
    let resolveFirst!: (v: unknown) => void;
    const first = new Promise((res) => { resolveFirst = res; });
    (fetchLedger as ReturnType<typeof vi.fn>)
      .mockReturnValueOnce(first) // 首屏 GET 挂起
      .mockResolvedValue({ ...LEDGER, today_income: "9999.00", month_net: "5555.00" }); // 入账后刷新
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"))!.trigger("click");
    await wrapper.find(".sale-amount-input").setValue("500");
    await wrapper.find(".sale-memo-input").setValue("卖给打包站");
    await wrapper.findAll("button").find((b) => b.text() === "确认入账")!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("9,999.00");
    resolveFirst(LEDGER); // 旧响应迟到
    await flushPromises();
    expect(wrapper.text()).toContain("9,999.00");
    expect(wrapper.text()).toContain("5,555.00"); // 新响应的净额未被旧响应盖回
  });
});
