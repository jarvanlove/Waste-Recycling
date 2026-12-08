import { createRouter, createWebHistory } from "vue-router";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", redirect: "/orders" },
    { path: "/orders", component: () => import("../views/OrdersView.vue") },
    { path: "/desk", component: () => import("../views/DeskView.vue") },
    { path: "/prices", component: () => import("../views/PricesView.vue") },
    { path: "/inventory", component: () => import("../views/InventoryView.vue") },
    { path: "/ledger", component: () => import("../views/LedgerView.vue") },
    { path: "/settings", component: () => import("../views/SettingsView.vue") },
  ],
});

export default router;
