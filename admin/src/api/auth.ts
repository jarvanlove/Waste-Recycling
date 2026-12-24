import { clearSession, getToken, setSession } from "./session";

export { clearSession, getToken, setSession };

import { http } from "./http";

export interface AdminLoginResp {
  token: string;
  expires_in: number;
  token_type: string;
}

export async function loginAdmin(password: string): Promise<AdminLoginResp> {
  const resp = await http.post<AdminLoginResp>("/admin/auth/login", { password });
  setSession(resp.data.token, resp.data.expires_in);
  return resp.data;
}

export async function changeAdminPassword(payload: { old_password: string; new_password: string }): Promise<{ ok: boolean }> {
  const resp = await http.post<{ ok: boolean }>("/admin/auth/change-password", payload);
  return resp.data;
}

export async function logoutAdmin(): Promise<void> {
  try {
    await http.post("/admin/auth/logout");
  } catch {
    // 无状态 HMAC token：本地丢弃即可退出，后端不可达也不阻塞退出
  } finally {
    clearSession();
  }
}
