import { flushPromises, mount } from "@vue/test-utils";
import ElementPlus from "element-plus";
import { describe, expect, it, vi } from "vitest";

const SITE = vi.hoisted(() => ({
  name: "仓笑",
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

import { fetchSite } from "../../api/settings";
import App from "../../App.vue";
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
    expect(nameInput.value).toBe("仓笑");
  });

  it("keeps a saved site name when the App's initial stale GET resolves late", async () => {
    let resolveSite!: (value: typeof SITE) => void;
    const pending = new Promise<typeof SITE>((resolve) => { resolveSite = resolve; });
    vi.mocked(fetchSite).mockReturnValueOnce(pending);
    const wrapper = mount(App, {
      global: {
        mocks: { $route: { path: "/settings" } },
        stubs: { "router-link": { template: "<a><slot /></a>" }, "router-view": true },
      },
    });

    window.dispatchEvent(new CustomEvent("site-name-changed", { detail: "新仓笑" }));
    await flushPromises();
    expect(wrapper.find(".brand-name").text()).toBe("新仓笑");

    resolveSite({ ...SITE, name: "旧站名" });
    await flushPromises();
    expect(wrapper.find(".brand-name").text()).toBe("新仓笑");
    wrapper.unmount();
  });
});
