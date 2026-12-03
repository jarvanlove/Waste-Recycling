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
  created_at: "2026-12-03T08:00:00", summary: "旧空调 ×1", total_estimated: "150.00",
  settled_amount: null,
  items: [{ category_id: 2, category_name: "旧空调", pricing_type: "unit", weight: null, quantity: 1, unit_price: "150.00", amount: "150.00", unit: "台" }],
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

const routeQuery = vi.hoisted(() => ({ value: {} as Record<string, string> }));
vi.mock("vue-router", () => ({
  useRoute: () => ({ query: routeQuery.value }),
}));

import { fetchAdminOrder } from "../../api/orders";
import { createSettlement, fetchTodaySummary } from "../../api/settlements";
import DeskView from "../DeskView.vue";

function mountView() {
  return mount(DeskView, { global: { plugins: [ElementPlus] } });
}

describe("DeskView 原型结构", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    routeQuery.value = {};
    (createSettlement as ReturnType<typeof vi.fn>).mockResolvedValue({
      order_id: 99, order_no: "R20261203-0099", amount: "4.44", method: "wechat_transfer",
    });
    (fetchTodaySummary as ReturnType<typeof vi.fn>).mockResolvedValue({ count: 3, total: "261.00" });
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
    expect(createSettlement).toHaveBeenCalledWith({
      order_id: null,
      items: [{ category_id: 1, weight: "5.55", unit_price: "0.80" }],
      method: "wechat_transfer",
    });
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
    expect(createSettlement).toHaveBeenCalledWith({
      order_id: null,
      items: [{ category_id: 1, weight: "4", unit_price: "0.75" }],
      method: "wechat_transfer",
    });
  });

  it("preloads an accepted order from ?order= and completes it with order_id", async () => {
    routeQuery.value = { order: "12" };
    const wrapper = mountView();
    await flushPromises();
    expect(fetchAdminOrder).toHaveBeenCalledWith(12);
    const text = wrapper.text();
    expect(text).toContain("R20261203-0012");
    expect(text).toContain("旧空调");
    expect(text).toContain("150.00");

    const payBtn = wrapper.findAll("button").find((b) => b.text() === "确认收款");
    await payBtn!.trigger("click");
    await flushPromises();
    expect(createSettlement).toHaveBeenCalledWith({
      order_id: 12,
      items: [{ category_id: 2, quantity: 1, unit_price: "150.00" }],
      method: "wechat_transfer",
    });
  });
});
