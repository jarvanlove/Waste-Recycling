import { flushPromises, mount } from "@vue/test-utils";
import ElementPlus from "element-plus";
import { beforeEach, describe, expect, it, vi } from "vitest";

// jsdom 无 ResizeObserver，el-table 依赖它
globalThis.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
} as unknown as typeof ResizeObserver;

function mountView() {
  return mount(PricesView, { global: { plugins: [ElementPlus] } });
}

vi.mock("../../api/prices", () => ({
  fetchCategories: vi.fn().mockResolvedValue([
    { category_id: 1, name: "纸板", parent_name: "纸类", pricing_type: "weight", unit_price: "0.80", unit: "kg" },
    { category_id: 2, name: "铜", parent_name: "金属", pricing_type: "weight", unit_price: null, unit: null },
  ]),
  saveTodayPrices: vi.fn().mockResolvedValue([]),
  fetchChanges: vi.fn().mockResolvedValue([]),
}));

import { saveTodayPrices } from "../../api/prices";
import PricesView from "../PricesView.vue";

describe("PricesView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders category rows and marks unpriced ones", async () => {
    const wrapper = mountView();
    await flushPromises();
    expect(wrapper.text()).toContain("纸板");
    expect(wrapper.text()).toContain("铜");
    expect(wrapper.text()).toContain("未定价");
  });

  it("saves only changed rows on save click", async () => {
    const wrapper = mountView();
    await flushPromises();
    (wrapper.vm as unknown as { edits: Record<number, number | undefined> }).edits[1] = 0.9;
    await flushPromises();
    const saveButton = wrapper.findAll("button").find((b) => b.text().includes("保存调价"));
    expect(saveButton).toBeDefined();
    await saveButton!.trigger("click");
    await flushPromises();
    expect(saveTodayPrices).toHaveBeenCalledTimes(1);
    expect(saveTodayPrices).toHaveBeenCalledWith([{ category_id: 1, unit_price: "0.90" }]);
  });
});
