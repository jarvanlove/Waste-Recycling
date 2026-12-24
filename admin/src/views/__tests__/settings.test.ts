import { flushPromises, mount } from "@vue/test-utils";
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
    { id: 2, name: "纸板", parent_id: 1, pricing_type: "weight", sort: 1, has_refs: true, child_count: 0, unit: "kg" },
    { id: 3, name: "旧电视", parent_id: 1, pricing_type: "unit", sort: 2, has_refs: false, child_count: 0, unit: "台" },
    { id: 4, name: "金属", parent_id: null, pricing_type: "weight", sort: 2, has_refs: false, child_count: 0 },
    { id: 5, name: "混装暂存", parent_id: 4, pricing_type: "weight", sort: 1, has_refs: false, child_count: 0, unit: "kg", is_system: true },
  ],
}));

vi.mock("../../api/settings", () => ({
  fetchSite: vi.fn().mockResolvedValue(SITE),
  saveSite: vi.fn().mockResolvedValue({ ...SITE, name: "验收站" }),
}));

vi.mock("../../api/llm", () => ({
  fetchLlmSettings: vi.fn().mockResolvedValue({
    llm_provider: "minimax", llm_primary_model: "", llm_backup_model: "", llm_auto_refresh: false,
    minimax_configured: true, deepseek_configured: true,
  }),
  saveLlmSettings: vi.fn(),
  fetchLlmModels: vi.fn().mockResolvedValue([]),
}));

vi.mock("../../api/auth", () => ({
  changeAdminPassword: vi.fn(),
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
import { changeAdminPassword } from "../../api/auth";
import SettingsView from "../SettingsView.vue";

function mountView() {
  return mount(SettingsView);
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

    expect(createCategory).toHaveBeenCalledWith({ name: "不锈钢", parent_id: 4, pricing_type: "unit", unit: "台" });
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

  it("uses uniform cat-op-btn on parent and child rows with red-outlined delete", async () => {
    const wrapper = mountView();
    await flushPromises();
    expect(wrapper.find(".cat-row-ops .cat-op-btn").exists()).toBe(true);
    expect(wrapper.find(".cat-row-ops .cat-del-btn").exists()).toBe(true);
    expect(wrapper.find(".c-op .cat-op-btn").exists()).toBe(true);
    expect(wrapper.find(".c-op .cat-del-btn").exists()).toBe(true);
  });

  it("locks unit to kg for weight and allows custom listbox unit for unit-priced category", async () => {
    const wrapper = mountView();
    await flushPromises();
    const rows = wrapper.findAll(".tr");
    // 按重品类弹窗只读 kg
    const weightRow = rows.find((r) => r.text().includes("纸板"))!;
    await weightRow.findAll("button").find((b) => b.text() === "编辑")!.trigger("click");
    expect(wrapper.find(".unit-readonly").text()).toContain("kg");
    expect(wrapper.find(".unit-listbox-btn").exists()).toBe(false);
    await wrapper.findAll(".modal-box button").find((b) => b.text() === "取消")!.trigger("click");

    // 按件品类自绘 listbox 选「个」
    const unitRow = wrapper.findAll(".tr").find((r) => r.text().includes("旧电视"))!;
    await unitRow.findAll("button").find((b) => b.text() === "编辑")!.trigger("click");
    expect(wrapper.find("select").exists()).toBe(false);
    await wrapper.find(".unit-listbox-btn").trigger("click");
    const opts = wrapper.findAll('.unit-listbox [role="option"]');
    expect(opts.length).toBe(5);
    await opts.find((o) => o.text().includes("个"))!.trigger("click");
    await wrapper.findAll(".modal-box button").find((b) => b.text() === "保存")!.trigger("click");
    await flushPromises();
    expect(updateCategory).toHaveBeenCalledWith(3, { unit: "个" });
    expect(wrapper.find(".settings-notice.is-success").text()).toContain("品类已更新");
  });

  it("shows inline error banner (no toast), simplified LLM placeholder and phone dial hint", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find("input[placeholder='仓笑']").setValue("   ");
    await wrapper.find("button.btn-save").trigger("click");
    await flushPromises();
    expect(wrapper.find(".settings-notice.is-warn").text()).toContain("站点名称不能为空");
    expect(wrapper.findAll('input[placeholder="默认（自动选择）"]').length).toBe(2);
    expect(wrapper.text()).toContain("保存后小程序可一键拨打");
  });

  it("系统内置品类「混装暂存」只展示不开放编辑/删除", async () => {
    const wrapper = mountView();
    await flushPromises();
    const sysRow = wrapper.findAll(".tr").find((r) => r.text().includes("混装暂存"))!;
    expect(sysRow.find(".sys-tag").exists()).toBe(true);
    expect(sysRow.find(".sys-tag").text()).toContain("系统内置");
    expect(sysRow.findAll("button").length).toBe(0);
  });

  it("设置分区为真实 Tab 切换：点哪个只展示哪个面板", async () => {
    const wrapper = mountView();
    await flushPromises();
    const disp = (sel: string) => (wrapper.find(sel).element as HTMLElement).style.display;
    // 默认只显示站点信息面板
    expect(disp("#sec-site")).not.toBe("none");
    expect(disp("#sec-cat")).toBe("none");
    expect(disp("#sec-llm")).toBe("none");
    expect(disp("#sec-acct")).toBe("none");
    expect(wrapper.find("[data-test='tab-site']").attributes("aria-selected")).toBe("true");

    // 切到品类管理：只显示品类面板
    await wrapper.find("[data-test='tab-cat']").trigger("click");
    expect(disp("#sec-site")).toBe("none");
    expect(disp("#sec-cat")).not.toBe("none");
    expect(disp("#sec-llm")).toBe("none");
    expect(wrapper.find("[data-test='tab-cat']").attributes("aria-selected")).toBe("true");

    // 切到引擎配置：只显示引擎面板
    await wrapper.find("[data-test='tab-llm']").trigger("click");
    expect(disp("#sec-site")).toBe("none");
    expect(disp("#sec-cat")).toBe("none");
    expect(disp("#sec-llm")).not.toBe("none");
    expect(disp("#sec-acct")).toBe("none");

    // 切到账号安全：只显示改密码面板
    await wrapper.find("[data-test='tab-acct']").trigger("click");
    expect(disp("#sec-site")).toBe("none");
    expect(disp("#sec-cat")).toBe("none");
    expect(disp("#sec-llm")).toBe("none");
    expect(disp("#sec-acct")).not.toBe("none");
  });

  it("页面内状态条可手动关闭", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find("input[placeholder='仓笑']").setValue("   ");
    await wrapper.find("button.btn-save").trigger("click");
    await flushPromises();
    expect(wrapper.find("[data-test='settings-notice']").exists()).toBe(true);
    await wrapper.find(".notice-close").trigger("click");
    expect(wrapper.find("[data-test='settings-notice']").exists()).toBe(false);
  });
});


describe("SettingsView 0.27.0 自助改密码", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    sessionStorage.clear();
    (changeAdminPassword as ReturnType<typeof vi.fn>).mockReset();
  });

  it("两次新密码不一致不调用接口；原密码错误内联报错且不踢下线；成功后清会话", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find("[data-test='tab-acct']").trigger("click");
    const inputs = wrapper.findAll("#sec-acct input[type='password']");
    expect(inputs.length).toBe(3);

    await inputs[0].setValue("OldPass!234");
    await inputs[1].setValue("NewPass!567");
    await inputs[2].setValue("Mismatch!1");
    await wrapper.find(".pwd-submit").trigger("click");
    expect(changeAdminPassword).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain("两次新密码不一致");

    sessionStorage.setItem("admin_session", "tok-current");
    sessionStorage.setItem("admin_session_expires_at", String(Date.now() + 3600000));
    (changeAdminPassword as ReturnType<typeof vi.fn>).mockRejectedValueOnce({
      response: { status: 401, data: { detail: "原密码不正确" } },
    });
    await inputs[2].setValue("NewPass!567");
    await wrapper.find(".pwd-submit").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("原密码不正确");
    expect(sessionStorage.getItem("admin_session")).toBe("tok-current");

    (changeAdminPassword as ReturnType<typeof vi.fn>).mockResolvedValueOnce({ ok: true });
    await wrapper.find(".pwd-submit").trigger("click");
    await flushPromises();
    expect(changeAdminPassword).toHaveBeenLastCalledWith({ old_password: "OldPass!234", new_password: "NewPass!567" });
    expect(sessionStorage.getItem("admin_session")).toBeNull();
  });
});
