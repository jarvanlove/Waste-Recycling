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

describe("PricesView 保存与抽屉的竞态", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("keeps drafts typed while a slow save is pending and only clears submitted rows", async () => {
    const { saveTodayPrices } = await import("../../api/prices");
    let resolveSave!: (v: unknown) => void;
    (saveTodayPrices as ReturnType<typeof vi.fn>).mockImplementation(
      () => new Promise((resolve) => { resolveSave = resolve; }),
    );
    const wrapper = mountView();
    await flushPromises();
    const vm = wrapper.vm as unknown as { edits: Record<number, number | undefined> };
    vm.edits[1] = 0.9;
    await flushPromises();
    const saveButton = wrapper.findAll("button").find((b) => b.text().includes("保存调价"))!;
    await saveButton.trigger("click");
    await flushPromises();
    // 保存请求未返回时又输入了另一行草稿
    vm.edits[2] = 5;
    expect(saveButton.attributes("disabled")).toBeDefined();
    resolveSave([]);
    await flushPromises();
    expect(vm.edits[1]).toBeUndefined();
    expect(vm.edits[2]).toBe(5);
  });

  it("shows the last-clicked category's changes even when responses arrive out of order", async () => {
    const { fetchChanges } = await import("../../api/prices");
    const pending = new Map<number, (v: unknown) => void>();
    (fetchChanges as ReturnType<typeof vi.fn>).mockImplementation(
      (id: number) => new Promise((resolve) => pending.set(id, resolve)),
    );
    const wrapper = mountView();
    await flushPromises();
    const recordButtons = wrapper.findAll("button").filter((b) => b.text() === "记录");
    await recordButtons[0].trigger("click"); // 纸板 id=1
    await recordButtons[1].trigger("click"); // 铜 id=2
    pending.get(2)!([{ old_price: "20.00", new_price: "21.00", changed_at: "t2" }]);
    await flushPromises();
    pending.get(1)!([{ old_price: "0.80", new_price: "0.90", changed_at: "t1" }]);
    await flushPromises();
    const vm = wrapper.vm as unknown as { changes: { new_price: string }[]; drawerTitle: string };
    expect(vm.drawerTitle).toContain("铜");
    expect(vm.changes).toEqual([{ old_price: "20.00", new_price: "21.00", changed_at: "t2" }]);
  });
});
