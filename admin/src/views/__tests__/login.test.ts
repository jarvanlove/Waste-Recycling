import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

const authMock = vi.hoisted(() => ({ loginAdmin: vi.fn() }));
vi.mock("../../api/auth", () => ({ loginAdmin: authMock.loginAdmin }));

vi.mock("../../api/settings", () => ({
  fetchSite: vi.fn().mockResolvedValue({
    name: "仓笑",
    addr: "青山区建设一路 128 号",
    hours: "周一至周日 8:30–19:30",
    phone: "",
  }),
}));

const routeState = vi.hoisted(() => ({ query: {} as Record<string, string> }));
const replaceSpy = vi.hoisted(() => vi.fn());
vi.mock("vue-router", () => ({
  useRoute: () => routeState,
  useRouter: () => ({ replace: replaceSpy }),
}));

import LoginView from "../LoginView.vue";

describe("LoginView 密码登录页", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    routeState.query = {};
    authMock.loginAdmin.mockResolvedValue({ token: "v1.x.y", expires_in: 43200 });
  });

  it("requires password client-side before calling API", async () => {
    const wrapper = mount(LoginView);
    await flushPromises();
    await wrapper.find("form.login-card").trigger("submit");
    expect(wrapper.text()).toContain("请输入登录密码");
    expect(authMock.loginAdmin).not.toHaveBeenCalled();
  });

  it("shows persistent inline error card from server detail and stays visible", async () => {
    authMock.loginAdmin.mockRejectedValueOnce({ response: { status: 401, data: { detail: "密码错误，请重新输入" } } });
    const wrapper = mount(LoginView);
    await flushPromises();
    await wrapper.find("#admin-password").setValue("bad-password");
    await wrapper.find("form.login-card").trigger("submit");
    await flushPromises();

    const alert = wrapper.find('[role="alert"]');
    expect(alert.exists()).toBe(true);
    expect(alert.text()).toContain("密码错误，请重新输入");
    // 常驻不消失（非 toast）：经过一段模拟时间仍在 DOM 中
    await new Promise((r) => setTimeout(r, 50));
    expect(wrapper.find('[role="alert"]').exists()).toBe(true);
    expect(replaceSpy).not.toHaveBeenCalled();
  });

  it("toggles password visibility and redirects to safe internal redirect only", async () => {
    routeState.query = { redirect: "/desk?order=12" };
    const wrapper = mount(LoginView);
    await flushPromises();
    const input = wrapper.find("#admin-password");
    expect((input.element as HTMLInputElement).type).toBe("password");
    await wrapper.find('button[aria-label="显示密码"]').trigger("click");
    expect((wrapper.find("#admin-password").element as HTMLInputElement).type).toBe("text");

    await input.setValue("correct-pass");
    await wrapper.find("form.login-card").trigger("submit");
    await flushPromises();
    expect(authMock.loginAdmin).toHaveBeenCalledWith("correct-pass");
    expect(replaceSpy).toHaveBeenCalledWith("/desk?order=12");

    // 开放重定向防护
    routeState.query = { redirect: "//evil.example.com" };
    const w2 = mount(LoginView);
    await flushPromises();
    await w2.find("#admin-password").setValue("correct-pass");
    await w2.find("form.login-card").trigger("submit");
    await flushPromises();
    expect(replaceSpy).toHaveBeenLastCalledWith("/orders");
  });
});
