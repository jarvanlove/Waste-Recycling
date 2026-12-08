import { flushPromises, mount } from "@vue/test-utils";
import ElementPlus from "element-plus";
import { describe, expect, it, vi } from "vitest";

const SITE = vi.hoisted(() => ({
  name: "青山回收站",
  hours: "周一至周日 8:30–19:30",
  addr: "青山区 建设一路 128 号",
  phone: "13000000000",
}));

vi.mock("../../api/settings", () => ({
  fetchSite: vi.fn().mockResolvedValue(SITE),
  saveSite: vi.fn().mockResolvedValue(SITE),
}));

vi.mock("../../api/categories", () => ({
  fetchCategoryList: vi.fn().mockResolvedValue({ items: [] }),
  createCategory: vi.fn(),
  updateCategory: vi.fn(),
  deleteCategory: vi.fn(),
}));

import SettingsView from "../SettingsView.vue";

describe("SettingsView 冒烟", () => {
  it("renders settings sections", async () => {
    const wrapper = mount(SettingsView, { global: { plugins: [ElementPlus] } });
    await flushPromises();
    const text = wrapper.text();
    expect(text).toContain("设置");
    expect(text).toContain("品类管理");
    expect(text).toContain("站点信息");
    expect(text).toContain("添加品类");
    // 站点名渲染在输入框 value 中
    const nameInput = wrapper.find("input.site-input").element as HTMLInputElement;
    expect(nameInput.value).toBe("青山回收站");
  });
});
