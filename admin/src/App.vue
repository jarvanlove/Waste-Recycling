<script setup lang="ts">
import { onMounted, onUnmounted, ref } from "vue";
import { fetchSite } from "./api/settings";

const siteName = ref("仓笑");
let siteNameVersion = 0;
function onSiteNameChanged(event: Event) {
  const name = (event as CustomEvent<string>).detail;
  if (name) {
    siteNameVersion += 1;
    siteName.value = name;
  }
}
onMounted(async () => {
  window.addEventListener("site-name-changed", onSiteNameChanged);
  const requestVersion = siteNameVersion;
  try {
    const name = (await fetchSite()).name || "仓笑";
    // 设置页可能先保存成功；迟到的初始 GET 不得覆盖事件带来的新名称。
    if (requestVersion === siteNameVersion) siteName.value = name;
  } catch {
    // 站点接口暂不可用时保持品牌兜底，不影响主作业页面
  }
});
onUnmounted(() => window.removeEventListener("site-name-changed", onSiteNameChanged));

const menus = [
  { path: "/orders", label: "订单看板" },
  { path: "/desk", label: "称重结算台" },
  { path: "/prices", label: "价目表" },
  { path: "/inventory", label: "库存" },
  { path: "/ledger", label: "流水账" },
  { path: "/settings", label: "设置" },
];

const now = new Date();
const today = `${now.getMonth() + 1}月${now.getDate()}日`;
</script>

<template>
  <!-- 外壳与原型 dir-1-admin 一致：品牌头 + 绿线选中导航 + 日期页脚 -->
  <div class="shell">
    <aside class="side">
      <div class="brand">
        <div class="brand-name">{{ siteName }}</div>
        <div class="brand-sub">站长端</div>
      </div>
      <nav class="nav">
        <router-link
          v-for="m in menus"
          :key="m.path"
          :to="m.path"
          class="nav-item"
          :class="{ 'nav-item-on': $route.path === m.path }"
        >
          {{ m.label }}
        </router-link>
      </nav>
      <div class="side-foot">{{ today }}</div>
    </aside>
    <main class="main">
      <router-view />
    </main>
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
  width: 208px;
  flex-shrink: 0;
  border-right: 1px solid var(--hairline);
  display: flex;
  flex-direction: column;
  padding: 26px 0 22px;
  box-sizing: border-box;
}

.brand {
  padding: 0 24px 18px;
  border-bottom: 1px solid var(--ink);
}

.brand-name {
  font-size: 17px;
  font-weight: 400;
  letter-spacing: 0.14em;
}

.brand-sub {
  font-size: 12px;
  color: var(--ink-soft);
  letter-spacing: 0.25em;
  margin-top: 6px;
}

.nav {
  margin-top: 14px;
  flex: 1;
  display: flex;
  flex-direction: column;
}

.nav-item {
  display: flex;
  align-items: center;
  min-height: 48px;
  padding: 0 24px;
  font-size: 14px;
  color: var(--ink-soft);
  border-left: 2px solid transparent;
  letter-spacing: 0.08em;
  text-decoration: none;
  transition: color 40ms ease-out;
}

.nav-item-on {
  color: var(--pine);
  border-left: 2px solid var(--pine);
}

.side-foot {
  padding: 16px 24px 0;
  border-top: 1px solid var(--hairline-soft);
  font-size: 12px;
  color: var(--ink-soft);
  line-height: 1.9;
}

.main {
  flex: 1;
  min-width: 0;
}
</style>
