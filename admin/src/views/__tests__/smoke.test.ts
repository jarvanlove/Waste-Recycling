import { flushPromises, mount } from "@vue/test-utils";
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

vi.mock("../../api/credits", () => ({
  fetchCredits: vi.fn().mockResolvedValue({ items: [], total_balance: "0.00", customer_count: 0 }),
}));

vi.mock("../../api/categories", () => ({
  fetchCategoryList: vi.fn().mockResolvedValue({ items: [] }),
  createCategory: vi.fn(),
  updateCategory: vi.fn(),
  deleteCategory: vi.fn(),
}));

vi.mock("vue-router", async (importOriginal) => {
  const mod = await importOriginal<typeof import("vue-router")>();
  return {
    ...mod,
    useRoute: () => ({ path: "/settings", fullPath: "/settings", meta: { title: "设置" }, query: {} }),
    useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  };
});

import { fetchSite } from "../../api/settings";
import App from "../../App.vue";
import SettingsView from "../SettingsView.vue";

describe("外壳与 Settings 冒烟", () => {
  it("renders settings sections without native select", async () => {
    const wrapper = mount(SettingsView);
    await flushPromises();
    const text = wrapper.text();
    expect(wrapper.find(".d-title").exists()).toBe(false);
    expect(text).toContain("品类管理");
    expect(text).toContain("站点信息");
    expect(text).toContain("添加品类");
    expect(wrapper.find("select").exists()).toBe(false);
    const nameInput = wrapper.find("input.site-input").element as HTMLInputElement;
    expect(nameInput.value).toBe("仓笑");
  });

  it("App keeps a saved site name when the initial stale GET resolves late", async () => {
    let resolveSite!: (value: typeof SITE) => void;
    const pending = new Promise<typeof SITE>((resolve) => { resolveSite = resolve; });
    vi.mocked(fetchSite).mockReturnValueOnce(pending);
    const wrapper = mount(App, {
      global: {
        stubs: { "router-link": { template: "<a><slot /></a>" }, "router-view": true },
      },
    });

    window.dispatchEvent(new CustomEvent("site-name-changed", { detail: "新仓笑" }));
    await flushPromises();
    expect(wrapper.find(".brand-name").text()).toBe("新仓笑");

    resolveSite({ ...SITE, name: "旧站名" });
    await flushPromises();
    expect(wrapper.find(".brand-name").text()).toBe("新仓笑");
    expect(wrapper.find(".d-user").exists()).toBe(false);
    expect(wrapper.find(".logout-btn").exists()).toBe(true);
    wrapper.unmount();
  });
});
