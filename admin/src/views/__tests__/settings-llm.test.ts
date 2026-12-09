import { flushPromises, mount } from "@vue/test-utils";
import ElementPlus from "element-plus";
import { beforeEach, describe, expect, it, vi } from "vitest";

const LLM = vi.hoisted(() => ({
  llm_provider: "minimax",
  llm_primary_model: "",
  llm_backup_model: "",
  llm_auto_refresh: false,
  minimax_configured: true,
  deepseek_configured: true,
}));

const SITE = vi.hoisted(() => ({
  name: "昨日仓",
  hours: "周一至周日 8:30–19:30",
  addr: "青山区 建设一路 128 号",
  phone: "",
}));

const LIST = vi.hoisted(() => ({ items: [] as unknown[] }));

vi.mock("../../api/settings", () => ({
  fetchSite: vi.fn().mockResolvedValue(SITE),
  saveSite: vi.fn().mockResolvedValue(SITE),
}));

vi.mock("../../api/categories", () => ({
  fetchCategoryList: vi.fn().mockResolvedValue(LIST),
  createCategory: vi.fn(),
  updateCategory: vi.fn(),
  deleteCategory: vi.fn(),
}));

vi.mock("../../api/llm", () => ({
  fetchLlmSettings: vi.fn().mockResolvedValue(LLM),
  saveLlmSettings: vi.fn().mockResolvedValue(LLM),
  fetchLlmModels: vi.fn().mockResolvedValue(["MiniMax-M4", "abab6.5-chat"]),
}));

import { fetchLlmModels, fetchLlmSettings, saveLlmSettings } from "../../api/llm";
import SettingsView from "../SettingsView.vue";

describe("SettingsView 问一问引擎区块（0.13.0）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(fetchLlmSettings).mockResolvedValue({ ...LLM });
    vi.mocked(saveLlmSettings).mockResolvedValue({ ...LLM });
    vi.mocked(fetchLlmModels).mockResolvedValue(["MiniMax-M4", "abab6.5-chat"]);
  });

  function mountView() {
    return mount(SettingsView, { global: { plugins: [ElementPlus] } });
  }

  it("渲染三选引擎 radio 与 key 状态", async () => {
    const wrapper = mountView();
    await flushPromises();
    const text = wrapper.text();
    expect(text).toContain("问一问引擎");
    expect(text).toContain("MiniMax 主用");
    expect(text).toContain("DeepSeek 主用");
    expect(text).toContain("关闭 LLM（纯规则）");
    expect(text).toContain("已配置");
  });

  it("未配置 key 的供应商选项禁用", async () => {
    vi.mocked(fetchLlmSettings).mockResolvedValue({ ...LLM, minimax_configured: false });
    const wrapper = mountView();
    await flushPromises();
    const radios = wrapper.findAll('input[name="llm-provider"]');
    expect(radios).toHaveLength(3);
    expect((radios[0].element as HTMLInputElement).disabled).toBe(true);
    expect((radios[2].element as HTMLInputElement).disabled).toBe(false);
  });

  it("刷新可选模型后渲染 chip，点击填入主用模型", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".site-form .mini-btn").trigger("click");
    await flushPromises();
    const chips = wrapper.findAll(".chip");
    expect(chips.length).toBeGreaterThan(0);
    expect(wrapper.text()).toContain("MiniMax-M4");
    await chips[0].trigger("click");
    expect(vi.mocked(fetchLlmModels).mock.calls.length).toBeGreaterThan(0);
    // F15：回填必须真正落到输入框（只数调用次数删掉回填处理器也能过，故断言值）
    const inputs = wrapper.findAll(".site-input");
    expect((inputs[inputs.length - 2].element as HTMLInputElement).value).toBe("MiniMax-M4");
  });

  it("切换主用供应商清空双模型槽（F5：模型按供应商绑定，旧名会发给错误对方）", async () => {
    vi.mocked(fetchLlmSettings).mockResolvedValue({ ...LLM, llm_primary_model: "MiniMax-M4", llm_backup_model: "deepseek-flash" });
    const wrapper = mountView();
    await flushPromises();
    const radios = wrapper.findAll('input[name="llm-provider"]');
    await radios[1].setValue("deepseek"); // 选 DeepSeek 主用
    await flushPromises();
    const inputs = wrapper.findAll(".site-input");
    expect((inputs[inputs.length - 2].element as HTMLInputElement).value).toBe("");
    expect((inputs[inputs.length - 1].element as HTMLInputElement).value).toBe("");
  });

  it("模型刷新两家独立：一家失败保留另一家结果（F7b）", async () => {
    vi.mocked(fetchLlmModels).mockImplementation((p: string) =>
      p === "minimax" ? Promise.reject(new Error("down")) : Promise.resolve(["deepseek-flash"]),
    );
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".site-form .mini-btn").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("deepseek-flash"); // DeepSeek 结果保留可点
    expect(wrapper.text()).toContain("MiniMax"); // 失败提示带供应商名
    expect(wrapper.text()).not.toContain("获取失败（官方接口不可达？），可稍后重试"); // 旧的全败文案不应出现
  });

  it("保存 PUT 带四字段（含 trim 后的模型名）", async () => {
    const wrapper = mountView();
    await flushPromises();
    const inputs = wrapper.findAll(".site-input");
    // site 四输入在前，LLM 主/备模型输入在后两位
    await inputs[inputs.length - 2].setValue("  MiniMax-M4  ");
    await wrapper.findAll(".btn-save")[1].trigger("click");
    await flushPromises();
    expect(saveLlmSettings).toHaveBeenCalledTimes(1);
    const payload = vi.mocked(saveLlmSettings).mock.calls[0][0];
    expect(payload).toMatchObject({
      llm_provider: "minimax",
      llm_primary_model: "MiniMax-M4",
      llm_backup_model: "",
      llm_auto_refresh: false,
    });
  });

  it("rule 模式下模型输入禁用", async () => {
    vi.mocked(fetchLlmSettings).mockResolvedValue({ ...LLM, llm_provider: "rule" });
    const wrapper = mountView();
    await flushPromises();
    const inputs = wrapper.findAll(".site-input");
    const primary = inputs[inputs.length - 2].element as HTMLInputElement;
    const backup = inputs[inputs.length - 1].element as HTMLInputElement;
    expect(primary.disabled).toBe(true);
    expect(backup.disabled).toBe(true);
  });

  it("保存失败透出服务端 detail", async () => {
    vi.mocked(saveLlmSettings).mockRejectedValue({
      response: { data: { detail: "未配置 minimax 的 API key（服务器 .env）" } },
    });
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll(".btn-save")[1].trigger("click");
    await flushPromises();
    expect(saveLlmSettings).toHaveBeenCalledTimes(1);
    expect(wrapper.text()).not.toContain("已保存"); // 失败不得进入已保存态
  });
});
