import { flushPromises, mount } from "@vue/test-utils";
import ElementPlus from "element-plus";
import { beforeEach, describe, expect, it, vi } from "vitest";

const BOARD = vi.hoisted(() => ({
  pending: [
    {
      id: 11, order_no: "R20261203-0011", type: "pickup", status: "pending",
      time_slot: "今天下午 14:00–17:00", address: "翠湖苑 3 栋 502",
      created_at: "2026-12-03T09:00:00", summary: "黄板纸 15kg", total_estimated: "18.00",
      settled_amount: null,
      items: [{ category_id: 1, category_name: "黄板纸", pricing_type: "weight", weight: "15.00", quantity: null, unit_price: "1.20", amount: "18.00", unit: "kg" }],
    },
  ],
  accepted: [
    {
      id: 12, order_no: "R20261203-0012", type: "pickup", status: "accepted",
      time_slot: "明天上午 9:00–12:00", address: "梧桐里 12 号 301",
      created_at: "2026-12-03T08:00:00", summary: "旧空调 ×1", total_estimated: "150.00",
      settled_amount: null,
      items: [{ category_id: 2, category_name: "旧空调", pricing_type: "unit", weight: null, quantity: 1, unit_price: "150.00", amount: "150.00", unit: "台" }],
    },
  ],
  done_today: [
    {
      id: 13, order_no: "R20261203-0013", type: "dropoff", status: "done",
      time_slot: null, address: null,
      created_at: "2026-12-03T07:30:00", summary: "杂塑 5.5kg", total_estimated: "12.40",
      settled_amount: "12.40",
      items: [{ category_id: 3, category_name: "杂塑", pricing_type: "weight", weight: "5.50", quantity: null, unit_price: "2.25", amount: "12.40", unit: "kg" }],
    },
  ],
  today_settled_count: 1,
  today_settled_total: "12.40",
}));

vi.mock("../../api/orders", () => ({
  fetchBoard: vi.fn().mockResolvedValue(BOARD),
  acceptOrder: vi.fn().mockResolvedValue({}),
  cancelOrder: vi.fn().mockResolvedValue({}),
  updateSlot: vi.fn().mockResolvedValue({}),
}));

const pushSpy = vi.hoisted(() => vi.fn());
vi.mock("vue-router", () => ({
  useRouter: () => ({ push: pushSpy }),
}));

import { acceptOrder, cancelOrder, fetchBoard, updateSlot } from "../../api/orders";
import OrdersView from "../OrdersView.vue";

function mountView() {
  return mount(OrdersView, { global: { plugins: [ElementPlus] } });
}

describe("OrdersView 原型结构", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (fetchBoard as ReturnType<typeof vi.fn>).mockResolvedValue(BOARD);
  });

  it("renders overview, three columns and cards per prototype", async () => {
    const wrapper = mountView();
    await flushPromises();
    const text = wrapper.text();
    expect(text).toContain("订单看板");
    // 概览：待接单 1 · 今日已完成 1 · 已付 ¥12.40
    expect(text).toContain("待接单");
    expect(text).toContain("今日已完成");
    expect(text).toContain("已付");
    expect(text).toContain("12.40");
    // 三列
    expect(text).toContain("已接单");
    expect(text).toContain("已完成");
    expect(text).toContain("1 单");
    // pending 卡
    expect(text).toContain("黄板纸 15kg");
    expect(text).toContain("预约 今天下午 14:00–17:00");
    expect(text).toContain("翠湖苑 3 栋 502");
    expect(text).toContain("接单");
    expect(text).toContain("取消");
    // accepted 卡
    expect(text).toContain("完成");
    expect(text).toContain("改时间");
    // done 卡：实付 + 已入账标签
    expect(text).toContain("实付");
    expect(text).toContain("已入账 · 详见流水账");
  });

  it("shows empty-column placeholder", async () => {
    (fetchBoard as ReturnType<typeof vi.fn>).mockResolvedValue({
      ...BOARD, pending: [],
    });
    const wrapper = mountView();
    await flushPromises();
    expect(wrapper.text()).toContain("暂时没有单");
  });

  it("accepts an order and refetches the board", async () => {
    const wrapper = mountView();
    await flushPromises();
    const acceptBtn = wrapper.findAll("button").find((b) => b.text() === "接单");
    await acceptBtn!.trigger("click");
    await flushPromises();
    expect(acceptOrder).toHaveBeenCalledWith(11);
    expect(fetchBoard).toHaveBeenCalledTimes(2);
  });

  it("cancels only after confirm modal", async () => {
    const wrapper = mountView();
    await flushPromises();
    const cancelBtn = wrapper.findAll("button").find((b) => b.text() === "取消");
    await cancelBtn!.trigger("click");
    await flushPromises();
    expect(cancelOrder).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain("确认取消该订单");
    const confirmBtn = wrapper.findAll("button").find((b) => b.text() === "确认取消");
    await confirmBtn!.trigger("click");
    await flushPromises();
    expect(cancelOrder).toHaveBeenCalledWith(11);
  });

  it("accepted card can also be cancelled after confirm (spec: 现场拒收)", async () => {
    const wrapper = mountView();
    await flushPromises();
    const acceptedCard = wrapper.findAll(".card").find((c) => c.text().includes("旧空调"));
    const cancelBtn = acceptedCard!.findAll("button").find((b) => b.text() === "取消");
    expect(cancelBtn, "accepted 卡须有取消出口").toBeTruthy();
    await cancelBtn!.trigger("click");
    await flushPromises();
    expect(cancelOrder).not.toHaveBeenCalled();
    const confirmBtn = wrapper.findAll("button").find((b) => b.text() === "确认取消");
    await confirmBtn!.trigger("click");
    await flushPromises();
    expect(cancelOrder).toHaveBeenCalledWith(12);
  });

  it("cycles to the next slot on 改时间", async () => {
    const wrapper = mountView();
    await flushPromises();
    const reslotBtn = wrapper.findAll("button").find((b) => b.text() === "改时间");
    await reslotBtn!.trigger("click");
    await flushPromises();
    // 明天上午 → 循环到 明天下午
    expect(updateSlot).toHaveBeenCalledWith(12, "明天下午 14:00–17:00");
  });

  it("完成 jumps to the settlement desk with the order preloaded", async () => {
    const wrapper = mountView();
    await flushPromises();
    const doneBtn = wrapper.findAll("button").find((b) => b.text() === "完成");
    await doneBtn!.trigger("click");
    expect(pushSpy).toHaveBeenCalledWith({ path: "/desk", query: { order: "12" } });
  });
});
