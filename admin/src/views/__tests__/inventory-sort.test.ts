import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

const INV = vi.hoisted(() => ({
  total_categories: 2,
  total_weight: "30.00",
  total_quantity: 0,
  items: [
    { category_id: 1, name: "混装暂存", parent_name: "其他", pricing_type: "weight", total_weight: "20.00", total_quantity: 0, last_in_at: "2026-12-23T10:00:00" },
    { category_id: 11, name: "黄板纸", parent_name: "纸类", pricing_type: "weight", total_weight: "10.00", total_quantity: 0, last_in_at: "2026-12-23T09:00:00" },
  ],
  recent: [],
  recent_total: 0,
  recent_page: 1,
  recent_page_size: 20,
}));

const BATCH_OPEN = vi.hoisted(() => ({
  id: 3, batch_no: "MB20261223-0003", order_id: 50, gross_amount: "60.00", discount_amount: "0.00", amount: "60.00",
  method: "cash", total_weight: "20.00", remaining_weight: "20.00", sorted_weight: "0.00", loss_weight: "0.00",
  status: "open", contact_name: "散客", contact_phone: "13800001111", memo: null, created_at: "2026-12-23T10:00:00", items: [],
}));

vi.mock("../../api/inventory", () => ({ fetchInventory: vi.fn().mockResolvedValue(INV) }));
vi.mock("../../api/categories", () => ({
  fetchCategoryList: vi.fn().mockResolvedValue({
    items: [
      { id: 1, name: "纸类", parent_id: null, pricing_type: "weight", sort: 1, has_refs: true, child_count: 1, unit: "kg" },
      { id: 11, name: "黄板纸", parent_id: 1, pricing_type: "weight", sort: 1, has_refs: true, child_count: 0, unit: "kg" },
      { id: 12, name: "混装暂存", parent_id: 1, pricing_type: "weight", sort: 2, has_refs: true, child_count: 0, unit: "kg" },
    ],
  }),
}));
vi.mock("../../api/mixed", () => ({
  fetchMixedBatches: vi.fn().mockResolvedValue({ items: [BATCH_OPEN], total: 1, open_count: 1 }),
  sortMixedBatch: vi.fn().mockResolvedValue({ ...BATCH_OPEN, remaining_weight: "8.00", sorted_weight: "12.00", items: [{ category_id: 11, category_name: "黄板纸", weight: "12.00", created_at: "2026-12-23T11:00:00" }] }),
}));

import { fetchMixedBatches, sortMixedBatch } from "../../api/mixed";
import { fetchInventory } from "../../api/inventory";
import InventoryView from "../InventoryView.vue";

describe("InventoryView 刀5混装批次拆包", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("opens sort drawer, filters out virtual category, blocks over-sort and submits sort", async () => {
    const wrapper = mount(InventoryView);
    await flushPromises();
    expect(wrapper.text()).toContain("MB20261223-0003");

    await wrapper.find(".mb-sort-btn").trigger("click");
    await flushPromises();
    expect(wrapper.find('[role="dialog"]').exists()).toBe(true);

    await wrapper.find(".sort-cat-btn").trigger("click");
    const opts = wrapper.findAll('.sort-cat-opt[role="option"]');
    expect(opts.length).toBe(1); // 混装暂存被排除
    expect(opts[0].text()).toBe("黄板纸");
    await opts[0].trigger("click");

    await wrapper.find('input[aria-label="第1行拆出重量"]').setValue("20.01");
    expect(wrapper.text()).toContain("超过批次剩余可拆重量");
    const confirm = wrapper.find(".sort-confirm");
    expect((confirm.element as HTMLButtonElement).disabled).toBe(true);

    await wrapper.find('input[aria-label="第1行拆出重量"]').setValue("12");
    expect((confirm.element as HTMLButtonElement).disabled).toBe(false);
    await confirm.trigger("click");
    await flushPromises();

    expect(sortMixedBatch).toHaveBeenCalledWith(3, expect.objectContaining({
      items: [{ category_id: 11, weight: "12.00" }],
    }));
    expect(wrapper.find('[role="dialog"]').exists()).toBe(false);
    expect(fetchMixedBatches).toHaveBeenCalledTimes(2); // 初次 + 提交后刷新
    expect(fetchInventory).toHaveBeenCalledTimes(2); // 库存净结余同步刷新
    expect(wrapper.text()).toContain("剩余可拆 8.00 kg");
  });
});
