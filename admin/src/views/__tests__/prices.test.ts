import { flushPromises, mount } from "@vue/test-utils";
import ElementPlus from "element-plus";
import { beforeEach, describe, expect, it, vi } from "vitest";

function mountView() {
  return mount(PricesView, { global: { plugins: [ElementPlus] } });
}

const CATEGORIES = vi.hoisted(() => ({
  date: "2026-12-02",
  published: false,
  items: [
    { category_id: 1, name: "纸板", parent_name: "纸类", pricing_type: "weight", unit_price: "0.80", prev_price: "0.70", unit: "kg" },
    { category_id: 2, name: "铜", parent_name: "金属", pricing_type: "weight", unit_price: null, prev_price: null, unit: null },
  ],
}));

vi.mock("../../api/prices", () => ({
  fetchCategories: vi.fn().mockResolvedValue(CATEGORIES),
  saveTodayPrices: vi.fn().mockResolvedValue({ ...CATEGORIES, published: true }),
  publishToday: vi.fn().mockResolvedValue({ ...CATEGORIES, published: true }),
  fetchChanges: vi.fn().mockResolvedValue([
    { category_name: "纸板", old_price: "0.70", new_price: "0.80", changed_at: "2026-12-02T08:30:00" },
  ]),
}));

import { fetchChanges, publishToday, saveTodayPrices } from "../../api/prices";
import PricesView from "../PricesView.vue";

describe("PricesView 原型结构", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (fetchChanges as ReturnType<typeof vi.fn>).mockResolvedValue([
      { category_name: "纸板", old_price: "0.70", new_price: "0.80", changed_at: "2026-12-02T08:30:00" },
    ]);
  });

  it("renders masthead, grouped rows, delta column and records per prototype", async () => {
    const wrapper = mountView();
    await flushPromises();
    const text = wrapper.text();
    // 报头 + 徽记 + 发布行
    expect(text).toContain("今日价目");
    expect(text).toContain("待发布");
    expect(text).toContain("发布今日价目");
    // 分组标签 + 行
    expect(text).toContain("纸类");
    expect(text).toContain("金属");
    expect(text).toContain("纸板");
    expect(text).toContain("未定价");
    // 涨跌列：0.80 vs 0.70 → ▲ +0.10
    expect(text).toContain("▲ +0.10");
    // 底部调价记录（全局，带品类名）
    expect(text).toContain("调价记录");
    expect(text).toContain("¥0.70 → ¥0.80");
    // 记录区不带 category_id
    expect(fetchChanges).toHaveBeenCalledWith();
  });

  it("adjusts a single row through the modal and saves only that row", async () => {
    const wrapper = mountView();
    await flushPromises();
    const adjustButtons = wrapper.findAll("button").filter((b) => b.text() === "调价");
    expect(adjustButtons.length).toBe(1); // 未定价行显示"定价"
    await adjustButtons[0].trigger("click");

    const input = wrapper.find("input.price-input");
    expect(input.exists()).toBe(true);
    await input.setValue("0.90");
    const confirm = wrapper.findAll("button").find((b) => b.text() === "确认调价")!;
    await confirm.trigger("click");
    await flushPromises();

    expect(saveTodayPrices).toHaveBeenCalledTimes(1);
    expect(saveTodayPrices).toHaveBeenCalledWith([{ category_id: 1, unit_price: "0.90" }]);
    // 保存后弹窗关闭、调价记录刷新
    expect(wrapper.find("input.price-input").exists()).toBe(false);
    expect(fetchChanges).toHaveBeenCalledTimes(2);
  });

  it("rejects invalid modal prices without calling the API", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").filter((b) => b.text() === "调价")[0].trigger("click");
    const input = wrapper.find("input.price-input");
    const confirm = wrapper.findAll("button").find((b) => b.text() === "确认调价")!;

    for (const bad of ["", "-1", "abc", "1.234"]) {
      await input.setValue(bad);
      await confirm.trigger("click");
      await flushPromises();
    }
    expect(saveTodayPrices).not.toHaveBeenCalled();
  });

  it("disables confirm while a slow save is pending", async () => {
    let resolveSave!: (v: unknown) => void;
    (saveTodayPrices as ReturnType<typeof vi.fn>).mockImplementation(
      () => new Promise((resolve) => { resolveSave = resolve; }),
    );
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").filter((b) => b.text() === "调价")[0].trigger("click");
    await wrapper.find("input.price-input").setValue("0.90");
    const confirm = wrapper.findAll("button").find((b) => b.text() === "确认调价")!;
    await confirm.trigger("click");
    await flushPromises();
    expect(confirm.attributes("disabled")).toBeDefined();
    resolveSave({ ...CATEGORIES, published: true });
    await flushPromises();
    expect(wrapper.find("input.price-input").exists()).toBe(false);
  });

  it("publishes today's list and shows the published state", async () => {
    const wrapper = mountView();
    await flushPromises();
    const publishButton = wrapper.findAll("button").find((b) => b.text() === "发布今日价目")!;
    await publishButton.trigger("click");
    await flushPromises();
    expect(publishToday).toHaveBeenCalledTimes(1);
    expect(wrapper.text()).toContain("已发布");
    expect(wrapper.findAll("button").some((b) => b.text() === "发布今日价目")).toBe(false);
  });
});
