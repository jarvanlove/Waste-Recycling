import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

function mountView() {
  return mount(PricesView);
}

const CATEGORIES = vi.hoisted(() => ({
  date: "2026-12-03",
  effective_date: "2026-12-02",
  published: false,
  items: [
    { category_id: 1, name: "纸板", parent_name: "纸类", pricing_type: "weight", unit_price: "0.80", prev_price: "0.70", unit: "kg" },
    { category_id: 2, name: "铜", parent_name: "金属", pricing_type: "weight", unit_price: null, prev_price: "40.00", unit: "kg" },
    { category_id: 3, name: "旧空调", parent_name: "家电", pricing_type: "unit", unit_price: "150.00", prev_price: "150.00", unit: "台" },
  ],
}));

vi.mock("../../api/prices", () => ({
  fetchCategories: vi.fn().mockResolvedValue(CATEGORIES),
  saveTodayPrices: vi.fn().mockImplementation(async (items: { category_id: number; unit_price: string }[]) => ({
    ...CATEGORIES,
    date: "2026-12-03",
    effective_date: "2026-12-03",
    published: true,
    items: CATEGORIES.items.map((it) => {
      const found = items.find((u) => u.category_id === it.category_id);
      return found ? { ...it, unit_price: found.unit_price, prev_price: it.unit_price ?? it.prev_price } : it;
    }),
  })),
  fetchChanges: vi.fn().mockResolvedValue([
    { category_name: "纸板", old_price: "0.70", new_price: "0.80", changed_at: "2026-12-02T08:30:00" },
  ]),
}));

import { fetchCategories, fetchChanges, saveTodayPrices } from "../../api/prices";
import PricesView from "../PricesView.vue";

describe("PricesView 行内批量改价（保存即生效、无发布按钮）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (fetchCategories as ReturnType<typeof vi.fn>).mockResolvedValue(CATEGORIES);
  });

  it("renders inline price inputs, 当前执行徽记, delta and records without publish or modal", async () => {
    const wrapper = mountView();
    await flushPromises();
    const text = wrapper.text();
    expect(text).toContain("今日价目");
    expect(text).toContain("当前执行 12月2日 价目");
    expect(text).not.toContain("发布今日价目");
    expect(text).not.toContain("待发布");
    expect(text).toContain("纸板");
    expect(text).toContain("金属");
    expect(text).toContain("▲ +0.10");

    const inputs = wrapper.findAll(".price-inline-input");
    expect(inputs.length).toBe(3);
    expect((inputs[0].element as HTMLInputElement).value).toBe("0.80");
    expect((inputs[1].element as HTMLInputElement).value).toBe("");
    expect((inputs[0].element as HTMLInputElement).type).toBe("text");
    expect(inputs[0].attributes("inputmode")).toBe("decimal");

    expect(text).toContain("¥0.70 → ¥0.80");
    expect(fetchChanges).toHaveBeenCalledWith();
    expect(wrapper.find("select").exists()).toBe(false);
  });

  it("marks modified rows, batches only changed items into one saveTodayPrices and refreshes", async () => {
    const wrapper = mountView();
    await flushPromises();
    const inputs = wrapper.findAll(".price-inline-input");
    await inputs[0].setValue("0.90");
    await inputs[1].setValue("40");
    expect(wrapper.text()).toContain("已修改 2 项");
    expect(wrapper.findAll(".row-mod").length).toBe(2);
    // 未点保存前不调接口
    expect(saveTodayPrices).not.toHaveBeenCalled();

    const saveBtn = wrapper.findAll("button").find((b) => b.text().includes("保存全部修改"))!;
    expect(saveBtn.text()).toContain("2");
    await saveBtn.trigger("click");
    await flushPromises();

    expect(saveTodayPrices).toHaveBeenCalledTimes(1);
    expect(saveTodayPrices).toHaveBeenCalledWith([
      { category_id: 1, unit_price: "0.90" },
      { category_id: 2, unit_price: "40.00" },
    ]);
    expect(wrapper.findAll(".row-mod").length).toBe(0);
    expect(wrapper.text()).toContain("已保存，小程序端立即生效");
    expect(fetchChanges).toHaveBeenCalledTimes(2);
  });

  it("放弃修改 restores drafts without API call; 按昨日价填入 only fills draft", async () => {
    const wrapper = mountView();
    await flushPromises();
    const firstInput = () => wrapper.findAll(".price-inline-input")[0];
    await firstInput().setValue("1.20");
    await wrapper.findAll("button").find((b) => b.text() === "放弃修改")!.trigger("click");
    expect((firstInput().element as HTMLInputElement).value).toBe("0.80");
    expect(saveTodayPrices).not.toHaveBeenCalled();

    await wrapper.findAll("button").find((b) => b.text().includes("按昨日价填入"))!.trigger("click");
    // 纸板 0.80→0.70、旧空调 150→150 不变、铜 空→40.00：只把昨日价填入草稿
    expect((wrapper.findAll(".price-inline-input")[0].element as HTMLInputElement).value).toBe("0.70");
    expect((wrapper.findAll(".price-inline-input")[1].element as HTMLInputElement).value).toBe("40.00");
    expect(saveTodayPrices).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain("已填入昨日价草稿");
  });

  it("rejects invalid drafts without calling API and disables save while pending", async () => {
    const wrapper = mountView();
    await flushPromises();
    for (const bad of ["0", "-1", "abc", "1.234"]) {
      await wrapper.findAll(".price-inline-input")[0].setValue(bad);
      await wrapper.findAll("button").find((b) => b.text().includes("保存全部修改"))!.trigger("click");
      await flushPromises();
    }
    expect(saveTodayPrices).not.toHaveBeenCalled();
    expect(wrapper.find('[role="alert"]').text()).toBeTruthy();

    // 慢请求期间保存按钮 disabled
    let resolveSave!: (v: unknown) => void;
    (saveTodayPrices as ReturnType<typeof vi.fn>).mockImplementationOnce(
      () => new Promise((resolve) => { resolveSave = resolve; }),
    );
    await wrapper.findAll(".price-inline-input")[0].setValue("0.95");
    const saveBtn = () => wrapper.find(".save-all-btn");
    await saveBtn().trigger("click");
    await flushPromises();
    expect((saveBtn().element as HTMLButtonElement).disabled).toBe(true);
    resolveSave({ ...CATEGORIES, effective_date: "2026-12-03", items: CATEGORIES.items });
    await flushPromises();
    expect(wrapper.findAll(".row-mod").length).toBe(0);
  });

  it("mobile mode renders card list editing instead of desktop table", async () => {
    const origMM = window.matchMedia;
    window.matchMedia = ((q: string) => ({
      matches: q.includes("max-width: 768px"), media: q, onchange: null,
      addListener: () => {}, removeListener: () => {},
      addEventListener: () => {}, removeEventListener: () => {}, dispatchEvent: () => false,
    })) as unknown as typeof window.matchMedia;
    try {
      const wrapper = mountView();
      await flushPromises();
      expect(wrapper.find(".price-cards").exists()).toBe(true);
      expect(wrapper.find("table.tbl").exists()).toBe(false);
      expect(wrapper.findAll(".price-inline-input").length).toBe(3);
      wrapper.unmount();
    } finally {
      window.matchMedia = origMM;
    }
  });
});
