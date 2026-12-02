import axios from "axios";

export const http = axios.create({
  baseURL: "/api",
  headers: {
    // 管理端令牌：本地默认值仅供开发，部署用 VITE_ADMIN_TOKEN 覆盖
    "X-Admin-Token": import.meta.env.VITE_ADMIN_TOKEN ?? "dev-admin-token",
  },
});
