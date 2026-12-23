import { beforeEach, describe, expect, it, vi } from "vitest";
import { clearSession, getToken, setSession } from "../api/auth";
import { http, setUnauthorizedHandler } from "../api/http";
import router from "../router";

function makeAdapter() {
  return vi.fn(async (config: { url?: string; headers?: Record<string, unknown> }) => ({
    data: { ok: true },
    status: 200,
    statusText: "OK",
    headers: {},
    config,
  }));
}

describe("管理端会话 http 拦截与路由准入", () => {
  beforeEach(async () => {
    sessionStorage.clear();
    clearSession();
    await router.push("/login").catch(() => {});
  });

  it("http never falls back to hardcoded/VITE token; only sends session token from sessionStorage", async () => {
    const adapter = makeAdapter();
    http.defaults.adapter = adapter;
    await http.get("/orders/board");
    expect(adapter.mock.calls[0][0].headers?.["X-Admin-Token"]).toBeUndefined();

    setSession("v1.test-token.sig", 43200);
    await http.get("/orders/board");
    expect(adapter.mock.calls[1][0].headers?.["X-Admin-Token"]).toBe("v1.test-token.sig");

    // 登录接口本身不附带旧会话 token
    await http.post("/admin/auth/login", { password: "x" });
    expect(adapter.mock.calls[2][0].headers?.["X-Admin-Token"]).toBeUndefined();
  });

  it("401 on protected API clears session and notifies handler; 401 on login API does not redirect", async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    setSession("expired-token", 3600);
    http.defaults.adapter = (async (config: unknown) => {
      const err = new Error("Unauthorized") as Error & { response?: { status: number }; config?: unknown };
      err.response = { status: 401 };
      err.config = config;
      throw err;
    }) as never;

    await expect(http.get("/orders/board")).rejects.toThrow("Unauthorized");
    expect(getToken()).toBe("");
    expect(handler).toHaveBeenCalledTimes(1);

    clearSession();
    setSession("still-here", 3600);
    await expect(http.post("/admin/auth/login", { password: "bad" })).rejects.toThrow("Unauthorized");
    expect(handler).toHaveBeenCalledTimes(1);
    expect(getToken()).toBe("still-here");
    setUnauthorizedHandler(null);
  });

  it("router guard redirects unauthenticated users to /login with redirect query and keeps logged-in away from /login", async () => {
    clearSession();
    await router.push("/orders");
    expect(router.currentRoute.value.path).toBe("/login");
    expect(router.currentRoute.value.query.redirect).toBe("/orders");

    setSession("valid-session-token", 3600);
    await router.push("/login");
    expect(router.currentRoute.value.path).toBe("/orders");
  });
});
