import { flushPromises, mount } from "@vue/test-utils";
import ElementPlus from "element-plus";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const INV = vi.hoisted(() => ({
  total_categories: 3,
  total_weight: "7.50",
  total_quantity: 1,
  items: [
    { category_id: 1, name: "黄板纸", parent_name: "废纸", pricing_type: "weight", total_weight: "5.00", total_quantity: 0, last_in_at: "2026-12-08T14:20:00" },
    { category_id: 2, name: "报纸", parent_name: "废纸", pricing_type: "weight", total_weight: "2.50", total_quantity: 0, last_in_at: "2026-12-08T11:00:00" },
    { category_id: 3, name: "旧空调", parent_name: "家电", pricing_type: "unit", total_weight: "0.00", total_quantity: 1, last_in_at: "2026-12-08T09:30:00" },
  ],
  recent: [
    { id: 2, category_name: "黄板纸", direction: "in", weight: "5.00", quantity: null, note: "R20261208-0003 结算入库", created_at: "2026-12-08T14:20:00" },
    { id: 1, category_name: "旧空调", direction: "in", weight: null, quantity: 1, note: "R20261208-0002 结算入库", created_at: "2026-12-08T09:30:00" },
  ],
}));

vi.mock("../../api/inventory", () => ({
  fetchInventory: vi.fn().mockResolvedValue(INV),
}));

import { fetchInventory } from "../../api/inventory";
import InventoryView from "../InventoryView.vue";

function mountView() {
  return mount(InventoryView, { global: { plugins: [ElementPlus] } });
}

describe("InventoryView 库存页（无原型基线，dir-1 语言推导）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-08T15:00:00"));
    (fetchInventory as ReturnType<typeof vi.fn>).mockResolvedValue(INV);
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("renders sum cells, grouped category rows and recent in-flows", async () => {
    const wrapper = mountView();
    await flushPromises();
    const text = wrapper.text();
    expect(text).toContain("库存");
    expect(text).toContain("在库品类");
    expect(text).toContain("在库总重");
    expect(text).toContain("在库总件");
    expect(text).toContain("3");
    expect(text).toContain("7.50 kg");
    expect(text).toContain("1 台");
    // 按大类分组
    expect(text).toContain("废纸");
    expect(text).toContain("家电");
    // 品类行：结余（衬线）与最近入库
    expect(text).toContain("黄板纸");
    expect(text).toContain("5.00 kg");
    expect(text).toContain("2.50 kg");
    expect(text).toContain("今天 14:20");
    // 最近流水段（双向，带品类名与方向标，同单多品类时可区分）
    expect(text).toContain("最近流水");
    expect(text).toContain("入库");
    expect(text).toContain("黄板纸 · R20261208-0003 结算入库");
    expect(text).toContain("旧空调 · R20261208-0002 结算入库");
  });

  it("marks outbound flows with 出库 badge in 最近流水", async () => {
    (fetchInventory as ReturnType<typeof vi.fn>).mockResolvedValue({
      ...INV,
      recent: [
        { id: 9, category_name: "黄板纸", direction: "out", weight: "1.00", quantity: null, note: "卖货出库 · 打包站拉走", created_at: "2026-12-08T16:40:00" },
        ...INV.recent,
      ],
    });
    const wrapper = mountView();
    await flushPromises();
    const text = wrapper.text();
    expect(text).toContain("最近流水");
    expect(text).toContain("出库");
    expect(text).toContain("黄板纸 · 卖货出库 · 打包站拉走");
  });

  it("shows unit-priced rows in 台, never as 0.00 kg", async () => {
    const wrapper = mountView();
    await flushPromises();
    const text = wrapper.text();
    expect(text).toContain("旧空调");
    expect(text).toContain("1 台");
    expect(text).not.toContain("0.00 kg");
  });

  it("shows both units side by side after a mid-life pricing-type change", async () => {
    (fetchInventory as ReturnType<typeof vi.fn>).mockResolvedValue({
      ...INV,
      items: [
        ...INV.items,
        // 改型前入库 50kg（按重流水）+ 改型后入库 1 台（按件流水）：两种计量都必须可见
        { category_id: 4, name: "旧冰箱", parent_name: "家电", pricing_type: "unit", total_weight: "50.00", total_quantity: 1, last_in_at: "2026-12-08T10:00:00" },
      ],
    });
    const wrapper = mountView();
    await flushPromises();
    const text = wrapper.text();
    expect(text).toContain("旧冰箱");
    expect(text).toContain("50.00 kg · 1 台");
  });

  it("shows empty state when no in-flows yet", async () => {
    (fetchInventory as ReturnType<typeof vi.fn>).mockResolvedValue({
      total_categories: 0,
      total_weight: "0.00",
      total_quantity: 0,
      items: [],
      recent: [],
    });
    const wrapper = mountView();
    await flushPromises();
    expect(wrapper.text()).toContain("暂无入库记录");
    expect(wrapper.text()).toContain("结算成功后自动入库");
  });

  it("shows error banner with retry on load failure", async () => {
    (fetchInventory as ReturnType<typeof vi.fn>).mockRejectedValue(new Error("boom"));
    const wrapper = mountView();
    await flushPromises();
    expect(wrapper.text()).toContain("库存加载失败");

    (fetchInventory as ReturnType<typeof vi.fn>).mockResolvedValue(INV);
    const retryBtn = wrapper.findAll("button").find((b) => b.text().includes("重试"));
    expect(retryBtn).toBeTruthy();
    await retryBtn!.trigger("click");
    await flushPromises();
    expect(fetchInventory).toHaveBeenCalledTimes(2);
    expect(wrapper.text()).toContain("黄板纸");
    expect(wrapper.text()).not.toContain("库存加载失败");
  });
});
