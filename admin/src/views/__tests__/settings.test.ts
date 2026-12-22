import { flushPromises, mount } from "@vue/test-utils";
import ElementPlus from "element-plus";
import { beforeEach, describe, expect, it, vi } from "vitest";

const SITE = vi.hoisted(() => ({
  name: "仓笑",
  hours: "周一至周日 8:30–19:30",
  addr: "青山区 建设一路 128 号",
  phone: "13000000000",
}));

const LIST = vi.hoisted(() => ({
  items: [
    { id: 1, name: "纸类", parent_id: null, pricing_type: "weight", sort: 1, has_refs: false, child_count: 2 },
    { id: 2, name: "纸板", parent_id: 1, pricing_type: "weight", sort: 1, has_refs: true, child_count: 0 },
    { id: 3, name: "旧电视", parent_id: 1, pricing_type: "unit", sort: 2, has_refs: false, child_count: 0 },
    { id: 4, name: "金属", parent_id: null, pricing_type: "weight", sort: 2, has_refs: false, child_count: 0 },
  ],
}));

vi.mock("../../api/settings", () => ({
  fetchSite: vi.fn().mockResolvedValue(SITE),
  saveSite: vi.fn().mockResolvedValue({ ...SITE, name: "验收站" }),
}));

vi.mock("../../api/categories", () => ({
  fetchCategoryList: vi.fn().mockResolvedValue(LIST),
  createCategory: vi.fn(),
  updateCategory: vi.fn(),
  deleteCategory: vi.fn().mockResolvedValue({ ok: true }),
}));

import {
  createCategory,
  deleteCategory,
  fetchCategoryList,
  updateCategory,
} from "../../api/categories";
import { saveSite } from "../../api/settings";
import SettingsView from "../SettingsView.vue";

function mountView() {
  return mount(SettingsView, { global: { plugins: [ElementPlus] } });
}

describe("SettingsView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (fetchCategoryList as ReturnType<typeof vi.fn>).mockResolvedValue(LIST);
  });

  it("renders category groups with mode tags and delete states per prototype", async () => {
    const wrapper = mountView();
    await flushPromises();
    const text = wrapper.text();
    expect(text).toContain("品类管理");
    expect(text).toContain("纸类");
    expect(text).toContain("纸板");
    expect(text).toContain("旧电视");
    expect(text).toContain("按重");
    expect(text).toContain("按件");
    // 被引用的叶子删除键置灰
    const rows = wrapper.findAll(".tr");
    const pricedRow = rows.find((r) => r.text().includes("纸板"))!;
    expect(pricedRow.find("button[disabled]").exists()).toBe(true);
    // 无引用叶子可删
    const freeRow = rows.find((r) => r.text().includes("旧电视"))!;
    expect(freeRow.find("button[disabled]").exists()).toBe(false);
  });

  it("saves site info with trimmed values", async () => {
    const wrapper = mountView();
    await flushPromises();
    const onSiteNameChanged = vi.fn();
    window.addEventListener("site-name-changed", onSiteNameChanged);
    await wrapper.find("input[placeholder='仓笑']").setValue(" 验收站 ");
    await wrapper.find("button.btn-save").trigger("click");
    await flushPromises();
    expect(saveSite).toHaveBeenCalledWith({
      name: "验收站",
      hours: "周一至周日 8:30–19:30",
      addr: "青山区 建设一路 128 号",
      phone: "13000000000",
    });
    expect(wrapper.text()).toContain("已保存");
    expect((onSiteNameChanged.mock.calls[0][0] as CustomEvent<string>).detail).toBe("验收站");
    window.removeEventListener("site-name-changed", onSiteNameChanged);
  });

  it("rejects empty site name without calling the API", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find("input[placeholder='仓笑']").setValue("   ");
    await wrapper.find("button.btn-save").trigger("click");
    await flushPromises();
    expect(saveSite).not.toHaveBeenCalled();
  });

  it("renames and switches pricing type through the edit modal", async () => {
    const wrapper = mountView();
    await flushPromises();
    const rows = wrapper.findAll(".tr");
    const row = rows.find((r) => r.text().includes("旧电视"))!;
    await row.findAll("button").find((b) => b.text() === "编辑")!.trigger("click");

    await wrapper.find(".modal-box input.modal-input").setValue("旧冰箱");
    await wrapper.find('input[name="edit-mode"][value="weight"]').setValue(true);
    await wrapper.findAll(".modal-box button").find((b) => b.text() === "保存")!.trigger("click");
    await flushPromises();

    expect(updateCategory).toHaveBeenCalledWith(3, { name: "旧冰箱", pricing_type: "weight" });
    expect(fetchCategoryList).toHaveBeenCalledTimes(2); // 初始 + 保存后重拉
  });

  it("creates a leaf under the selected parent with chosen pricing type", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find("button.add-btn").trigger("click");

    await wrapper.find('input[name="add-parent"][value="4"]').setValue(true);
    await wrapper.find(".modal-box input.modal-input").setValue("不锈钢");
    await wrapper.find('input[name="add-mode"][value="unit"]').setValue(true);
    await wrapper.findAll(".modal-box button").find((b) => b.text() === "添加")!.trigger("click");
    await flushPromises();

    expect(createCategory).toHaveBeenCalledWith({ name: "不锈钢", parent_id: 4, pricing_type: "unit" });
  });

  it("creates a parent when 新建大类 is selected", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find("button.add-btn").trigger("click");
    await wrapper.find('input[name="add-parent"][value="new"]').setValue(true);
    await wrapper.find(".modal-box input.modal-input").setValue("电器");
    await wrapper.findAll(".modal-box button").find((b) => b.text() === "添加")!.trigger("click");
    await flushPromises();

    expect(createCategory).toHaveBeenCalledWith({ name: "电器" });
  });

  it("deletes an unreferenced category after confirm", async () => {
    const wrapper = mountView();
    await flushPromises();
    const rows = wrapper.findAll(".tr");
    const row = rows.find((r) => r.text().includes("旧电视"))!;
    await row.findAll("button").find((b) => b.text() === "删除")!.trigger("click");
    await wrapper.findAll(".modal-box button").find((b) => b.text() === "确认删除")!.trigger("click");
    await flushPromises();

    expect(deleteCategory).toHaveBeenCalledWith(3);
    expect(wrapper.findAll(".modal-box").length).toBe(0);
  });
});
