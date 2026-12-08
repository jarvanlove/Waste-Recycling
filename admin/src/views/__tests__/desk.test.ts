import { flushPromises, mount } from "@vue/test-utils";
import ElementPlus from "element-plus";
import { beforeEach, describe, expect, it, vi } from "vitest";

const TODAY = vi.hoisted(() => ({
  date: "2026-12-03",
  effective_date: "2026-12-03",
  items: [
    { category_id: 1, category_name: "纸板", parent_name: "纸类", pricing_type: "weight", unit_price: "0.80", prev_price: "0.70", unit: "kg" },
    { category_id: 2, category_name: "旧空调", parent_name: "家电", pricing_type: "unit", unit_price: "150.00", prev_price: null, unit: "台" },
  ],
}));

const PRELOAD_ORDER = vi.hoisted(() => ({
  id: 12, order_no: "R20261203-0012", type: "pickup", status: "accepted",
  time_slot: "明天上午 9:00–12:00", address: "梧桐里 12 号 301",
  created_at: "2026-12-03T08:00:00", summary: "旧空调 ×1", total_estimated: "140.00",
  settled_amount: null,
  // 下单时快照价 140.00，今日价目已调到 150.00 —— 结算必须按称重日价
  items: [{ category_id: 2, category_name: "旧空调", pricing_type: "unit", weight: null, quantity: 1, unit_price: "140.00", amount: "140.00", unit: "台" }],
}));

vi.mock("../../api/prices", () => ({
  fetchTodayPrices: vi.fn().mockResolvedValue(TODAY),
}));

vi.mock("../../api/settlements", () => ({
  createSettlement: vi.fn().mockResolvedValue({
    order_id: 99, order_no: "R20261203-0099", amount: "4.44", method: "wechat_transfer",
  }),
  fetchTodaySummary: vi.fn().mockResolvedValue({ count: 3, total: "261.00" }),
}));

vi.mock("../../api/orders", () => ({
  fetchAdminOrder: vi.fn().mockResolvedValue(PRELOAD_ORDER),
}));

const routeState = vi.hoisted(() => ({ obj: null as unknown as { query: Record<string, string> } }));
vi.mock("vue-router", async () => {
  const { reactive } = await import("vue");
  routeState.obj = reactive({ query: {} as Record<string, string> });
  return { useRoute: () => routeState.obj };
});

import { fetchAdminOrder } from "../../api/orders";
import { createSettlement, fetchTodaySummary } from "../../api/settlements";
import DeskView from "../DeskView.vue";

function mountView() {
  return mount(DeskView, { global: { plugins: [ElementPlus] } });
}

describe("DeskView 原型结构", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    routeState.obj.query = {};
    (createSettlement as ReturnType<typeof vi.fn>).mockResolvedValue({
      order_id: 99, order_no: "R20261203-0099", amount: "4.44", method: "wechat_transfer",
    });
    (fetchTodaySummary as ReturnType<typeof vi.fn>).mockResolvedValue({ count: 3, total: "261.00" });
    (fetchAdminOrder as ReturnType<typeof vi.fn>).mockResolvedValue(PRELOAD_ORDER);
  });

  it("renders category tree, weigh column, bill and today summary per prototype", async () => {
    const wrapper = mountView();
    await flushPromises();
    const text = wrapper.text();
    expect(text).toContain("称重结算台");
    expect(text).toContain("纸类");
    expect(text).toContain("纸板");
    expect(text).toContain("¥0.80/kg");
    expect(text).toContain("本单明细");
    expect(text).toContain("还没有明细");
    expect(text).toContain("结算方式");
    expect(text).toContain("微信转账");
    expect(text).toContain("现金");
    expect(text).toContain("已收");
    expect(text).toContain("261.00");
  });

  it("adds a weighed line with server-style half-up amount and pays", async () => {
    const wrapper = mountView();
    await flushPromises();
    const qtyInput = wrapper.find(".big-input");
    await qtyInput.setValue("5.55");
    expect(wrapper.text()).toContain("4.44"); // 0.80×5.55 行金额
    const addBtn = wrapper.findAll("button").find((b) => b.text() === "加入明细");
    await addBtn!.trigger("click");
    expect(wrapper.text()).toContain("纸板");
    expect(wrapper.text()).toContain("合计");

    const payBtn = wrapper.findAll("button").find((b) => b.text() === "确认收款");
    await payBtn!.trigger("click");
    await flushPromises();
    expect(createSettlement).toHaveBeenCalledWith(
      expect.objectContaining({
        order_id: null,
        items: [{ category_id: 1, weight: "5.55" }], // 未手改单价不带 override，服务端取称重日价
        method: "wechat_transfer",
      }),
    );
    const firstKey = (createSettlement as ReturnType<typeof vi.fn>).mock.calls[0][0]
      .idempotency_key as string;
    expect(firstKey).toMatch(/^[0-9a-f-]{36}$/);
    // 已入账盒
    expect(wrapper.text()).toContain("已入账");
    expect(wrapper.text()).toContain("R20261203-0099");
    expect(fetchTodaySummary).toHaveBeenCalledTimes(2); // 初始 + 入账后刷新

    // 再开一单重置
    const again = wrapper.findAll("button").find((b) => b.text() === "再开一单");
    await again!.trigger("click");
    expect(wrapper.text()).toContain("还没有明细");
  });

  it("rejects fractional quantity for unit-priced category", async () => {
    const wrapper = mountView();
    await flushPromises();
    const cat = wrapper.findAll(".cat-item").find((c) => c.text().includes("旧空调"));
    await cat!.trigger("click");
    await wrapper.find(".big-input").setValue("1.5");
    const addBtn = wrapper.findAll("button").find((b) => b.text() === "加入明细");
    await addBtn!.trigger("click");
    expect(wrapper.text()).toContain("数量需为整数");
    expect(wrapper.text()).toContain("还没有明细");
  });

  it("uses overridden unit price in amount and payload", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".price-input").setValue("0.75");
    await wrapper.find(".big-input").setValue("4");
    expect(wrapper.text()).toContain("3.00");
    const addBtn = wrapper.findAll("button").find((b) => b.text() === "加入明细");
    await addBtn!.trigger("click");
    const payBtn = wrapper.findAll("button").find((b) => b.text() === "确认收款");
    await payBtn!.trigger("click");
    await flushPromises();
    expect(createSettlement).toHaveBeenCalledWith(
      expect.objectContaining({
        order_id: null,
        items: [{ category_id: 1, weight: "4", unit_price: "0.75" }],
        method: "wechat_transfer",
      }),
    );
  });

  it("preloads an accepted order from ?order= priced at today's list, pays without override", async () => {
    routeState.obj.query = { order: "12" };
    const wrapper = mountView();
    await flushPromises();
    expect(fetchAdminOrder).toHaveBeenCalledWith(12);
    const text = wrapper.text();
    expect(text).toContain("R20261203-0012");
    expect(text).toContain("旧空调");
    expect(text).not.toContain("140.00"); // 快照昨价不得入账（称重日价）
    expect(text).toContain("150.00");

    const payBtn = wrapper.findAll("button").find((b) => b.text() === "确认收款");
    await payBtn!.trigger("click");
    await flushPromises();
    expect(createSettlement).toHaveBeenCalledWith(
      expect.objectContaining({
        order_id: 12,
        items: [{ category_id: 2, quantity: 1 }], // 未手改不带 unit_price，服务端按今日价目
        method: "wechat_transfer",
      }),
    );
  });

  it("blocks payment when the ?order= preload fails instead of degrading to walk-in", async () => {
    routeState.obj.query = { order: "12" };
    (fetchAdminOrder as ReturnType<typeof vi.fn>).mockRejectedValue(new Error("boom"));
    const wrapper = mountView();
    await flushPromises();
    expect(wrapper.text()).toContain("订单加载失败");

    // 加一行明细后收款仍被拦截：不得静默开散客单
    await wrapper.find(".big-input").setValue("2");
    const addBtn = wrapper.findAll("button").find((b) => b.text() === "加入明细");
    await addBtn!.trigger("click");
    const payBtn = wrapper.findAll("button").find((b) => b.text() === "确认收款");
    await payBtn!.trigger("click");
    await flushPromises();
    expect(createSettlement).not.toHaveBeenCalled();
  });

  it("summary failure does not block order preload", async () => {
    routeState.obj.query = { order: "12" };
    (fetchTodaySummary as ReturnType<typeof vi.fn>).mockRejectedValue(new Error("boom"));
    const wrapper = mountView();
    await flushPromises();
    expect(wrapper.text()).toContain("R20261203-0012");
    expect(wrapper.text()).not.toContain("加载失败，请刷新重试");
  });

  it("reloads the target order when the route query changes", async () => {
    const wrapper = mountView();
    await flushPromises();
    expect(wrapper.text()).toContain("还没有明细");
    routeState.obj.query = { order: "12" };
    await flushPromises();
    expect(fetchAdminOrder).toHaveBeenCalledWith(12);
    expect(wrapper.text()).toContain("R20261203-0012");
  });

  it("replaces an existing line of the same category instead of duplicating it", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".big-input").setValue("5.55");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    await wrapper.find(".big-input").setValue("2");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    expect(wrapper.findAll(".bill-row").length).toBe(1);
    expect(wrapper.text()).toContain("1.60"); // 0.80×2 覆盖旧行

    const payBtn = wrapper.findAll("button").find((b) => b.text() === "确认收款");
    await payBtn!.trigger("click");
    await flushPromises();
    expect(createSettlement).toHaveBeenCalledWith(
      expect.objectContaining({
        order_id: null,
        items: [{ category_id: 1, weight: "2" }],
        method: "wechat_transfer",
      }),
    );
  });

  it("reuses the same idempotency key when a failed payment is retried, rotates after 再开一单", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".big-input").setValue("2");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");

    (createSettlement as ReturnType<typeof vi.fn>).mockRejectedValueOnce(new Error("network"));
    let payBtn = wrapper.findAll("button").find((b) => b.text() === "确认收款");
    await payBtn!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("结算结果未明");

    // 账单未清空：重试必须复用同键（服务端幂等重放），不得换新键重复入账
    (createSettlement as ReturnType<typeof vi.fn>).mockResolvedValue({
      order_id: 99, order_no: "R20261203-0099", amount: "1.60", method: "wechat_transfer",
    });
    payBtn = wrapper.findAll("button").find((b) => b.text() === "确认收款");
    await payBtn!.trigger("click");
    await flushPromises();
    const calls = (createSettlement as ReturnType<typeof vi.fn>).mock.calls;
    expect(calls[1][0].idempotency_key).toBe(calls[0][0].idempotency_key);

    // 再开一单 = 新账单换新键
    await wrapper.findAll("button").find((b) => b.text() === "再开一单")!.trigger("click");
    await wrapper.find(".big-input").setValue("1");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    payBtn = wrapper.findAll("button").find((b) => b.text() === "确认收款");
    await payBtn!.trigger("click");
    await flushPromises();
    const calls2 = (createSettlement as ReturnType<typeof vi.fn>).mock.calls;
    expect(calls2[2][0].idempotency_key).not.toBe(calls2[0][0].idempotency_key);
  });

  it("locks the bill after an ambiguous failure: no edits, retry replays the identical payload", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".big-input").setValue("2");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    expect(wrapper.findAll(".bill-row").length).toBe(1);

    (createSettlement as ReturnType<typeof vi.fn>).mockRejectedValueOnce(new Error("network"));
    await wrapper.findAll("button").find((b) => b.text() === "确认收款")!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("账单已锁定");

    // 锁定态：加明细 / 删行 / 换品类都被拦截，账单保持原样
    await wrapper.find(".big-input").setValue("9");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    await wrapper.findAll("button").find((b) => b.text() === "×")!.trigger("click");
    const ac = wrapper.findAll(".cat-item").find((c) => c.text().includes("旧空调"));
    await ac!.trigger("click");
    expect(wrapper.findAll(".bill-row").length).toBe(1);
    expect(wrapper.text()).toContain("纸板");

    // 原样重试：payload 与首请求逐字段相同（同键安全重放）
    (createSettlement as ReturnType<typeof vi.fn>).mockResolvedValue({
      order_id: 99, order_no: "R20261203-0099", amount: "1.60", method: "wechat_transfer",
    });
    await wrapper.findAll("button").find((b) => b.text() === "确认收款")!.trigger("click");
    await flushPromises();
    const calls = (createSettlement as ReturnType<typeof vi.fn>).mock.calls;
    expect(calls[1][0]).toEqual(calls[0][0]);
    expect(wrapper.text()).toContain("已入账");

    // 再开一单后恢复可编辑
    await wrapper.findAll("button").find((b) => b.text() === "再开一单")!.trigger("click");
    await wrapper.find(".big-input").setValue("1");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    expect(wrapper.findAll(".bill-row").length).toBe(1);
  });

  it("keeps the bill editable when the server returns a definite 4xx error", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".big-input").setValue("2");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");

    (createSettlement as ReturnType<typeof vi.fn>).mockRejectedValueOnce({
      response: { data: { detail: "合计金额超出可受理范围" } },
    });
    await wrapper.findAll("button").find((b) => b.text() === "确认收款")!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("合计金额超出可受理范围");
    expect(wrapper.text()).not.toContain("账单已锁定"); // 服务端已有结论，允许改单

    await wrapper.find(".big-input").setValue("1");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    expect(wrapper.text()).toContain("0.80"); // 0.80×1 覆盖旧行
  });

  it("rejects an overridden price with more than two decimals", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".price-input").setValue("0.755");
    await wrapper.find(".big-input").setValue("10");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    expect(wrapper.text()).toContain("单价最多两位小数");
    expect(wrapper.text()).toContain("还没有明细");
  });
});
