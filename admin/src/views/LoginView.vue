<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import heroUrl from "../assets/hero.jpg";
import { loginAdmin } from "../api/auth";
import { fetchSite } from "../api/settings";
import UiIcon from "../components/UiIcon.vue";

const route = useRoute();
const router = useRouter();

const siteName = ref("仓笑");
const siteAddr = ref("");
const siteHours = ref("");
const password = ref("");
const showPwd = ref(false);
const loading = ref(false);
const errorMsg = ref("");
const pwdChanged = route.query.pwd === "1";

onMounted(async () => {
  try {
    const site = await fetchSite();
    if (site.name) siteName.value = site.name;
    siteAddr.value = site.addr || "";
    siteHours.value = site.hours || "";
  } catch {
    // 登录页品牌兜底，不阻塞站长输入密码
  }
});

function safeRedirect(): string {
  const r = route.query.redirect;
  if (typeof r === "string" && r.startsWith("/") && !r.startsWith("//")) return r;
  return "/orders";
}

async function onSubmit() {
  if (loading.value) return;
  if (!password.value) {
    errorMsg.value = "请输入登录密码";
    return;
  }
  loading.value = true;
  errorMsg.value = "";
  try {
    await loginAdmin(password.value);
    await router.replace(safeRedirect());
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
    errorMsg.value = typeof detail === "string" ? detail : "无法连接服务端，请检查网络后重试";
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <div class="login-page">
    <aside class="login-side">
      <div class="brand-row">
        <div class="logo-box">{{ siteName.slice(0, 1) || "仓" }}</div>
        <div>
          <div class="brand-title">{{ siteName }}</div>
          <div class="brand-sub">站长工作台　经营管理后台</div>
        </div>
      </div>
      <div class="hero-wrap">
        <img :src="heroUrl" alt="仓笑废品回收站点" class="hero-img" />
        <div class="hero-caption">明码实价每一天　记账清楚每一笔</div>
      </div>
      <div class="side-meta">
        <div v-if="siteAddr" class="meta-line"><UiIcon name="pin" :size="15" /><span>{{ siteAddr }}</span></div>
        <div v-if="siteHours" class="meta-line"><UiIcon name="clock" :size="15" /><span>营业时间　{{ siteHours }}</span></div>
      </div>
      <div class="side-foot">{{ siteName }}站点专用后台　仅限授权站长登录</div>
    </aside>

    <main class="login-main">
      <div class="mobile-brand">
        <div class="logo-box sm">{{ siteName.slice(0, 1) || "仓" }}</div>
        <span>{{ siteName }} · 站长工作台</span>
      </div>
      <form class="login-card" novalidate @submit.prevent="onSubmit">
      <div v-if="pwdChanged" class="pwd-changed-tip" role="status">密码已修改，请用新密码登录</div>
        <div class="login-title">密码登录</div>
        <div class="login-desc">登录后可接单、称重结算与调整今日价目</div>
        <label class="pwd-label" for="admin-password">登录密码</label>
        <div class="u-input pwd-wrap" :class="{ 'pwd-focus': password }">
          <UiIcon name="shield" :size="17" />
          <input
            id="admin-password"
            v-model="password"
            :type="showPwd ? 'text' : 'password'"
            autocomplete="current-password"
            placeholder="请输入登录密码"
            aria-label="登录密码"
          />
          <button
            type="button"
            class="eye-btn"
            :aria-label="showPwd ? '隐藏密码' : '显示密码'"
            @click="showPwd = !showPwd"
          >
            <UiIcon name="eye" :size="18" />
          </button>
        </div>
        <div class="pwd-hints"><span>登录状态保持 12 小时</span><span>连续输错将临时锁定</span></div>
        <div v-if="errorMsg" class="login-error" role="alert">
          <UiIcon name="alert" :size="16" />
          <span>{{ errorMsg }}</span>
        </div>
        <button type="submit" class="d-btn d-btn-p login-btn" :disabled="loading">
          {{ loading ? "登录中…" : "登 录" }}
        </button>
        <div class="login-note"><UiIcon name="shield" :size="14" /><span>站长本人专用账号　请妥善保管密码</span></div>
      </form>
    </main>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100vh;
  display: flex;
  background: var(--paper);
  color: var(--ink);
}
.login-side {
  width: 520px;
  flex-shrink: 0;
  background: var(--board);
  border-right: 1px solid var(--line);
  padding: 64px 52px 36px;
  display: flex;
  flex-direction: column;
}
.brand-row { display: flex; align-items: center; gap: 14px; }
.logo-box {
  width: 50px;
  height: 50px;
  font-size: 26px;
  font-weight: 700;
  border-radius: 14px;
  background: var(--pine-grad);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
}
.logo-box.sm { width: 38px; height: 38px; font-size: 20px; border-radius: 10px; }
.brand-title { font-size: 26px; font-weight: 700; letter-spacing: 0.08em; }
.brand-sub { font-size: 13px; color: var(--ink-3); margin-top: 2px; }
.hero-wrap {
  margin-top: 42px;
  height: 280px;
  border-radius: 20px;
  position: relative;
  overflow: hidden;
}
.hero-img { width: 100%; height: 100%; object-fit: cover; display: block; }
.hero-caption {
  position: absolute;
  inset: 0;
  background: linear-gradient(180deg, transparent 40%, rgba(26, 26, 24, 0.62));
  display: flex;
  align-items: flex-end;
  padding: 20px 22px;
  color: #fff;
  font-size: 15px;
  font-weight: 500;
}
.side-meta { margin-top: 26px; font-size: 13px; color: var(--ink-2); line-height: 2; display: flex; flex-direction: column; gap: 4px; }
.meta-line { display: flex; align-items: center; gap: 8px; }
.side-foot { margin-top: auto; padding-top: 32px; font-size: 12px; color: var(--ink-3); }

.login-main { flex: 1; min-width: 0; display: flex; align-items: center; justify-content: center; padding: 32px 20px; }
.mobile-brand { display: none; }
.login-card {
  width: 100%;
  max-width: 420px;
  padding: 36px 38px;
  border-radius: 20px;
  background: #fff;
  border: 1px solid var(--line-soft);
  box-shadow: var(--shadow-pop);
}
.login-title { font-size: 24px; font-weight: 700; }
.login-desc { font-size: 13px; color: var(--ink-3); margin-top: 6px; }
.pwd-label { display: block; font-size: 14px; font-weight: 600; margin: 26px 0 8px; }
.pwd-wrap { height: 48px; border-radius: 12px; color: var(--ink-3); }
.pwd-focus { border-color: var(--pine); box-shadow: 0 0 0 3px rgba(47, 93, 58, 0.1); }
.pwd-wrap input { letter-spacing: 1px; font-size: 16px; }
.eye-btn {
  width: 40px;
  height: 40px;
  border: none;
  background: transparent;
  color: var(--ink-3);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  margin-right: -10px;
}
.pwd-hints { font-size: 12px; color: var(--ink-3); margin-top: 9px; display: flex; justify-content: space-between; }
.login-error {
  margin-top: 14px;
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--danger-bg);
  border: 1px solid rgba(168, 55, 43, 0.4);
  color: var(--danger);
  font-size: 13px;
  line-height: 1.5;
}
.login-error :first-child { margin-top: 2px; }
.login-btn { width: 100%; height: 48px; font-size: 16px; border-radius: 12px; margin-top: 22px; }
.login-note { display: flex; align-items: center; justify-content: center; gap: 6px; font-size: 12px; color: var(--ink-3); margin-top: 20px; }

@media (max-width: 960px) {
  .login-side { display: none; }
  .login-main { flex-direction: column; justify-content: center; }
  .mobile-brand { display: flex; align-items: center; gap: 10px; font-size: 17px; font-weight: 700; margin-bottom: 20px; }
}
@media (max-width: 480px) {
  .login-card { padding: 26px 20px; }
}
.pwd-changed-tip { margin-bottom: 12px; padding: 10px 12px; border-radius: 8px; background: #e8f1ea; color: var(--pine); font-size: 13px; font-weight: 600; }
</style>