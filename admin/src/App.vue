<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { logoutAdmin } from "./api/auth";
import { getToken } from "./api/session";
import { fetchSite } from "./api/settings";
import { fetchCredits } from "./api/credits";
import UiIcon from "./components/UiIcon.vue";

const route = useRoute();
const router = useRouter();

const siteName = ref("仓笑");
let siteNameVersion = 0;
function onSiteNameChanged(event: Event) {
  const name = (event as CustomEvent<string>).detail;
  if (name) {
    siteNameVersion += 1;
    siteName.value = name;
  }
}
const creditCount = ref(0);
async function refreshCreditCount() {
  if (!getToken()) { creditCount.value = 0; return; }
  try {
    const r = await fetchCredits();
    creditCount.value = r.customer_count || 0;
  } catch {
    // 角标拉取失败静默降级，不打断作业
  }
}
function onCreditsChanged() { void refreshCreditCount(); }

onMounted(async () => {
  window.addEventListener("site-name-changed", onSiteNameChanged);
  window.addEventListener("credits-changed", onCreditsChanged);
  void refreshCreditCount();
  const requestVersion = siteNameVersion;
  try {
    const name = (await fetchSite()).name || "仓笑";
    if (requestVersion === siteNameVersion) siteName.value = name;
  } catch {
    // 站点接口暂不可用时保持品牌兜底，不影响主作业页面
  }
});
onUnmounted(() => {
  window.removeEventListener("site-name-changed", onSiteNameChanged);
  window.removeEventListener("credits-changed", onCreditsChanged);
  window.removeEventListener("keydown", onGlobalKey);
});

const menus = [
  { path: "/orders", label: "订单看板", icon: "list" },
  { path: "/desk", label: "称重结算台", icon: "scale" },
  { path: "/prices", label: "今日价目", icon: "yuan" },
  { path: "/inventory", label: "库存", icon: "box" },
  { path: "/credits", label: "欠款管理", icon: "wallet" },
  { path: "/ledger", label: "流水账", icon: "file" },
  { path: "/settings", label: "设置", icon: "settings" },
];

const isLoginPage = computed(() => route.path === "/login");
const pageTitle = computed(() => (typeof route.meta?.title === "string" ? route.meta.title : "站长工作台"));

const drawerOpen = ref(false);
const confirmLogout = ref(false);
const loggingOut = ref(false);

function closeDrawer() {
  drawerOpen.value = false;
}
watch(() => route.fullPath, () => {
  drawerOpen.value = false;
});

function onGlobalKey(e: KeyboardEvent) {
  if (e.key === "Escape") {
    drawerOpen.value = false;
    confirmLogout.value = false;
  }
}
onMounted(() => window.addEventListener("keydown", onGlobalKey));

async function doLogout() {
  if (loggingOut.value) return;
  loggingOut.value = true;
  try {
    await logoutAdmin();
    confirmLogout.value = false;
    drawerOpen.value = false;
    await router.push("/login");
  } finally {
    loggingOut.value = false;
  }
}
</script>

<template>
  <router-view v-if="isLoginPage" />
  <div v-else class="shell">
    <!-- 移动端顶栏：汉堡 + 当前页标题（≤960px 显示） -->
    <header class="mob-bar">
      <div class="mob-bar-left">
        <button
          type="button"
          class="mob-icon-btn"
          :aria-label="drawerOpen ? '收起导航菜单' : '展开导航菜单'"
          :aria-expanded="drawerOpen"
          aria-controls="admin-side-nav"
          @click="drawerOpen = !drawerOpen"
        >
          <UiIcon name="menu" :size="20" />
        </button>
        <span class="mob-title">{{ pageTitle }}</span>
      </div>
      <span class="mob-brand">{{ siteName }}</span>
    </header>

    <button v-if="drawerOpen" type="button" class="drawer-mask" aria-label="关闭导航菜单" @click="closeDrawer"></button>

    <aside id="admin-side-nav" class="side" :class="{ 'side-open': drawerOpen }" aria-label="主导航">
      <div class="d-brand">
        <div class="d-logo">{{ siteName.slice(0, 1) || "仓" }}</div>
        <div>
          <div class="brand-name">{{ siteName }}</div>
          <div class="brand-sub">站长工作台</div>
        </div>
      </div>
      <nav class="nav">
        <router-link
          v-for="m in menus"
          :key="m.path"
          :to="m.path"
          class="nav-item"
          :class="{ 'nav-item-on': route.path === m.path }"
        >
          <UiIcon :name="m.icon" :size="18" />
          <span>{{ m.label }}</span>
          <span v-if="m.path === '/credits' && creditCount > 0" class="nav-badge">{{ creditCount }}</span>
        </router-link>
      </nav>
      <div class="side-foot">
        <div class="d-user">
          <div class="d-avatar">站</div>
          <div class="d-user-text">
            <div class="d-user-name">站长</div>
            <div class="d-user-site">{{ siteName }}</div>
          </div>
        </div>
        <button type="button" class="logout-btn" @click="confirmLogout = true">
          <UiIcon name="logout" :size="16" />
          <span>退出登录</span>
        </button>
      </div>
    </aside>

    <main class="main">
      <router-view />
    </main>

    <!-- 退出登录自绘二次确认 -->
    <div v-if="confirmLogout" class="u-overlay" @click.self="confirmLogout = false">
      <div class="u-modal logout-modal" role="dialog" aria-modal="true" aria-labelledby="logout-title">
        <div class="logout-title" id="logout-title">确认退出登录？</div>
        <div class="logout-body">退出后需重新输入站长密码才能进入工作台。</div>
        <div class="logout-actions">
          <button type="button" class="d-btn d-btn-o" @click="confirmLogout = false">再想想</button>
          <button type="button" class="d-btn d-btn-p" :disabled="loggingOut" @click="doLogout">
            {{ loggingOut ? "退出中…" : "确认退出" }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.shell {
  display: flex;
  min-height: 100vh;
  background: var(--paper);
  color: var(--ink);
}

.side {
  position: sticky;
  top: 0;
  height: 100vh;
  width: 216px;
  flex-shrink: 0;
  background: var(--paper);
  border-right: 1px solid var(--line);
  display: flex;
  flex-direction: column;
  padding: 20px 12px 16px;
  z-index: 40;
}

.d-brand { display: flex; align-items: center; gap: 11px; padding: 4px 8px 18px; }
.d-logo {
  width: 40px;
  height: 40px;
  border-radius: 11px;
  background: var(--pine-grad);
  color: #fff;
  font-size: 20px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
}
.brand-name { font-size: 18px; font-weight: 700; letter-spacing: 0.06em; }
.brand-sub { font-size: 12px; color: var(--ink-3); margin-top: 1px; }

.nav { margin-top: 10px; flex: 1; display: flex; flex-direction: column; gap: 4px; }
.nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 44px;
  padding: 0 12px;
  border-radius: var(--r-sm);
  color: var(--ink-2);
  font-size: 14px;
  font-weight: 500;
  text-decoration: none;
}
.nav-item:hover { background: var(--surface-soft); }
.nav-item-on { background: var(--pine-tint); color: var(--pine); font-weight: 600; }
.nav-badge { margin-left: auto; min-width: 22px; height: 20px; padding: 0 6px; border-radius: 999px; background: var(--ochre-bg); color: var(--ochre); border: 1px solid rgba(134, 101, 29, 0.3); font-size: 12px; font-weight: 700; display: inline-flex; align-items: center; justify-content: center; }
.nav-item-on:hover { background: var(--pine-tint); }

.side-foot { border-top: 1px solid var(--line-soft); padding-top: 12px; }
.d-user { display: flex; align-items: center; gap: 9px; padding: 4px 8px 10px; }
.d-avatar {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background: var(--pine-tint-2);
  color: var(--pine);
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: 13px;
}
.d-user-text { min-width: 0; }
.d-user-name { font-size: 13px; font-weight: 600; }
.d-user-site { font-size: 12px; color: var(--ink-3); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 130px; }
.logout-btn {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 9px;
  min-height: 44px;
  padding: 0 12px;
  border: none;
  border-radius: 10px;
  background: transparent;
  color: var(--ink-3);
  font-size: 13px;
}
.logout-btn:hover { background: var(--danger-bg); color: var(--danger); }

.main { flex: 1; min-width: 0; background: var(--paper); }

.mob-bar {
  display: none;
  position: sticky;
  top: 0;
  z-index: 30;
  background: var(--paper);
  border-bottom: 1px solid var(--line);
  padding: 0 12px;
  min-height: 56px;
  align-items: center;
  justify-content: space-between;
}
.mob-bar-left { display: flex; align-items: center; gap: 10px; }
.mob-icon-btn {
  width: 44px;
  height: 44px;
  border-radius: 10px;
  border: 1px solid var(--line);
  background: var(--surface-soft);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.mob-title { font-size: 17px; font-weight: 600; }
.mob-brand { font-size: 13px; color: var(--pine); font-weight: 600; margin-right: 4px; }
.drawer-mask {
  position: fixed;
  inset: 0;
  border: none;
  background: rgba(26, 26, 24, 0.34);
  z-index: 35;
  cursor: default;
}

.logout-modal { max-width: 400px; }
.logout-title { font-size: 18px; font-weight: 700; }
.logout-body { margin-top: 10px; font-size: 14px; color: var(--ink-2); }
.logout-actions { display: flex; justify-content: flex-end; gap: 10px; margin-top: 22px; }

@media (max-width: 960px) {
  .shell { flex-direction: column; }
  .mob-bar { display: flex; }
  .side {
    position: fixed;
    top: 0;
    left: 0;
    bottom: 0;
    height: 100vh;
    width: 250px;
    transform: translateX(-105%);
    transition: transform 160ms ease-out;
    box-shadow: var(--shadow-pop);
  }
  .side-open { transform: translateX(0); }
}
</style>
