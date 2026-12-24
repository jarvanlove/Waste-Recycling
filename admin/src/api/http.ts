import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";
import { clearSession, getToken } from "./session";

// 管理端鉴权唯一来源：sessionStorage 中的密码会话 token（绝不再用 VITE_ADMIN_TOKEN 构建期硬编码）
export const http = axios.create({ baseURL: "/api" });

http.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const url = config.url ?? "";
  const token = getToken();
  if (token && !url.startsWith("/admin/auth/login")) {
    config.headers.set("X-Admin-Token", token);
  }
  return config;
});

type UnauthorizedHandler = (currentPath: string) => void;
let onUnauthorized: UnauthorizedHandler | null = null;

export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  onUnauthorized = handler;
}

http.interceptors.response.use(
  (resp) => resp,
  (err: AxiosError) => {
    const status = err.response?.status;
    const url = (err.config?.url as string | undefined) ?? "";
    if (status === 401 && !url.startsWith("/admin/auth/login") && !url.startsWith("/admin/auth/change-password")) {
      clearSession();
      if (typeof window !== "undefined" && onUnauthorized) {
        onUnauthorized(window.location.pathname + window.location.search);
      }
    }
    return Promise.reject(err);
  },
);
