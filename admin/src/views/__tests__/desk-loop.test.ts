import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

const TODAY = vi.hoisted(() => ({
  date: "2026-12-23",
  effective_date: "2026-12-23",
  items: [
    { category_id: 1, category_name: "黄板纸", parent_name: "废纸", pricing_type: "weight", unit_price: "2.00", prev_price: null, unit: "kg" },
  ],
}));

vi.mock("../../api/prices", () => ({ fetchTodayPrices: vi.fn().mockResolvedValue(TODAY) }));
vi.mock("../../api/settings", () => ({ fetchSite: vi.fn().mockResolvedValue({ name: "仓笑", addr: "测试路 1 号", phone: "02712345678" }) }));
vi.mock("../../api/orders", () => ({
  fetchAdminOrder: vi.fn(),
  fetchBoard: vi.fn().mockResolvedValue({ pending: [], accepted: [], done_today: [], today_settled_count: 0, today_settled_total: "0" }),
}));
vi.mock("../../api/settlements", () => ({
  createSettlement: vi.fn().mockResolvedValue({
    order_id: 90, order_no: "R20261223-0090", amount: "20.00", gross_amount: "20.00", discount_amount: "0.00", method: "credit",
  }),
  fetchTodaySummary: vi.fn().mockResolvedValue({ count: 1, total: "20.00" }),
}));
vi.mock("../../api/mixed", () => ({
  createMixedBatch: vi.fn().mockResolvedValue({
    id: 5, batch_no: "MB20261223-0005", order_id: 91, gross_amount: "66.66", discount_amount: "0.66", amount: "66.00",
    method: "wechat_transfer", total_weight: "20.00", remaining_weight: "20.00", sorted_weight: "0.00", loss_weight: "0.00",
    status: "open", contact_name: "", contact_phone: "", memo: null, created_at: "2026-12-23T10:00:00", items: [],
  }),
  fetchMixedBatches: vi.fn(),
  sortMixedBatch: vi.fn(),
}));

import { createMixedBatch } from "../../api/mixed";
import { createSettlement } from "../../api/settlements";
import DeskView from "../DeskView.vue";

vi.mock("vue-router", () => ({
  useRoute: () => ({ query: {}, path: "/desk" }),
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

describe("DeskView 刀5赊账与混装/小票", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("credit settlement requires valid customer phone and shows credit receipt with print button", async () => {
    const wrapper = mount(DeskView);
    await flushPromises();
    await wrapper.find('input[aria-label="称重重量"]').setValue("10");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");

    const creditRadio = wrapper.findAll(".cols .radio-item").find((b) => b.text().includes("赊账挂账"))!;
    await creditRadio.trigger("click");
    const payBtn = wrapper.find(".pay-btn");
    expect(payBtn.text()).toContain("赊账挂账");
    await payBtn.trigger("click");
    expect(createSettlement).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain("赊账挂账请先填写客户 11 位手机号");

    await wrapper.find('input[aria-label="散客手机号"]').setValue("13800001111");
    await payBtn.trigger("click");
    await flushPromises();
    expect(createSettlement).toHaveBeenCalledWith(expect.objectContaining({ method: "credit", contact_phone: "13800001111" }));
    expect(wrapper.text()).toContain("已挂账（赊账未付）");

    const printSpy = vi.spyOn(window, "print").mockImplementation(() => {});
    const printBtn = wrapper.findAll("button").find((b) => b.text().includes("打印 80mm 小票"))!;
    await printBtn.trigger("click");
    expect(printSpy).toHaveBeenCalledTimes(1);
    expect(wrapper.find(".print-only-area").text()).toContain("赊账未付 ¥20.00");
    printSpy.mockRestore();
  });

  it("mixed mode posts exact lump-sum amount and discount without unit-price multiplication", async () => {
    const wrapper = mount(DeskView);
    await flushPromises();
    await wrapper.findAll(".mode-btn").find((b) => b.text() === "混装一口价")!.trigger("click");
    await wrapper.find('input[aria-label="混装总重量"]').setValue("20");
    await wrapper.find('input[aria-label="混装一口价金额"]').setValue("66.66");
    await wrapper.find('input[aria-label="混装抹零优惠"]').setValue("0.66");

    const submit = wrapper.findAll("button").find((b) => b.text().includes("确认付款并入混装批次"))!;
    expect((submit.element as HTMLButtonElement).disabled).toBe(false);
    await submit.trigger("click");
    await flushPromises();
    expect(createMixedBatch).toHaveBeenCalledWith(expect.objectContaining({
      total_weight: "20.00", gross_amount: "66.66", discount_amount: "0.66", method: "wechat_transfer",
    }));
    expect(wrapper.text()).toContain("MB20261223-0005");
    expect(wrapper.text()).toContain("66.00");
  });
});
