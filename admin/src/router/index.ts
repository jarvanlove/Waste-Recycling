import { createRouter, createWebHistory } from "vue-router";
import { setUnauthorizedHandler } from "../api/http";
import { getToken } from "../api/session";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/login", component: () => import("../views/LoginView.vue"), meta: { title: "密码登录", public: true } },
    { path: "/", redirect: "/orders" },
    { path: "/orders", component: () => import("../views/OrdersView.vue"), meta: { title: "订单看板" } },
    { path: "/desk", component: () => import("../views/DeskView.vue"), meta: { title: "称重结算台" } },
    { path: "/prices", component: () => import("../views/PricesView.vue"), meta: { title: "今日价目" } },
    { path: "/inventory", component: () => import("../views/InventoryView.vue"), meta: { title: "库存" } },
    { path: "/credits", component: () => import("../views/CreditsView.vue"), meta: { title: "欠款管理" } },
    { path: "/ledger", component: () => import("../views/LedgerView.vue"), meta: { title: "流水账" } },
    { path: "/settings", component: () => import("../views/SettingsView.vue"), meta: { title: "设置" } },
  ],
});

router.beforeEach((to) => {
  const token = getToken();
  if (to.meta.public) {
    if (token) return { path: "/orders" };
    return true;
  }
  if (!token) {
    return { path: "/login", query: to.fullPath !== "/" ? { redirect: to.fullPath } : {} };
  }
  return true;
});

// API 401 统一清会话跳登录（带防循环：已在 /login 不再 push）
setUnauthorizedHandler((currentFullPath) => {
  if (router.currentRoute.value.path !== "/login") {
    const query = currentFullPath && currentFullPath !== "/" ? { redirect: currentFullPath } : {};
    void router.push({ path: "/login", query });
  }
});

export default router;
