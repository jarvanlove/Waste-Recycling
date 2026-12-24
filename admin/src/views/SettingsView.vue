<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
/* 页面内自绘状态条（常驻到下一次操作，便于读屏与核对；不再依赖任何第三方 Toast） */
const notice = ref<{ type: "success" | "warn" | "error"; text: string } | null>(null);
function showNotice(type: "success" | "warn" | "error", text: string) {
  notice.value = { type, text };
}
function closeNotice() {
  notice.value = null;
}
/* 分区 Tab 切换：点哪个只展示哪个面板（键盘左右方向键可在 Tab 间移动） */
type SettingsTabKey = "site" | "cat" | "llm" | "acct";
const activeTab = ref<SettingsTabKey>("site");
function selectTab(key: SettingsTabKey) {
  activeTab.value = key;
}
function onTabKeydown(e: KeyboardEvent, idx: number) {
  const order: SettingsTabKey[] = ["site", "cat", "llm", "acct"];
  let next = -1;
  if (e.key === "ArrowRight") next = (idx + 1) % order.length;
  else if (e.key === "ArrowLeft") next = (idx + order.length - 1) % order.length;
  if (next >= 0) {
    e.preventDefault();
    selectTab(order[next]);
    document.getElementById(`tab-${order[next]}`)?.focus();
  }
}
import {
  createCategory,
  deleteCategory,
  fetchCategoryList,
  updateCategory,
  type CategoryItem,
} from "../api/categories";
import {
  fetchLlmModels,
  fetchLlmSettings,
  saveLlmSettings,
  type LlmSettings,
} from "../api/llm";
import { fetchSite, saveSite } from "../api/settings";
import { changeAdminPassword } from "../api/auth";
import { clearSession } from "../api/session";
import { useRouter } from "vue-router";

const router = useRouter();
const pwdOld = ref("");
const pwdNew = ref("");
const pwdConfirm = ref("");
const pwdSaving = ref(false);

async function onChangePassword() {
  if (pwdSaving.value) return;
  if (!pwdOld.value) {
    showNotice("warn", "请填写当前密码");
    return;
  }
  if (pwdNew.value.length < 8 || pwdNew.value !== pwdNew.value.trim()) {
    showNotice("warn", "新密码至少 8 位且首尾不含空格");
    return;
  }
  if (pwdNew.value !== pwdConfirm.value) {
    showNotice("warn", "两次新密码不一致");
    return;
  }
  pwdSaving.value = true;
  try {
    await changeAdminPassword({ old_password: pwdOld.value, new_password: pwdNew.value });
    clearSession();
    pwdOld.value = pwdNew.value = pwdConfirm.value = "";
    showNotice("success", "密码已修改，请用新密码重新登录");
    if (router) await router.push({ path: "/login", query: { pwd: "1" } }).catch(() => {});
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
    showNotice("error", typeof detail === "string" ? detail : "密码修改失败，请稍后重试");
  } finally {
    pwdSaving.value = false;
  }
}

/* ---------- 站点信息 ---------- */
const site = ref({ name: "", hours: "", addr: "", phone: "" });
const siteLoaded = ref(false);
const siteSaving = ref(false);
const siteSavedAt = ref("");

const SITE_LIMITS: Record<string, number> = { name: 20, hours: 40, addr: 80, phone: 20 };

async function loadSite() {
  try {
    site.value = await fetchSite();
    siteLoaded.value = true;
  } catch {
    showNotice("error", "站点信息加载失败，请确认后端已启动");
  }
}

async function onSaveSite() {
  for (const [key, limit] of Object.entries(SITE_LIMITS)) {
    const value = site.value[key as keyof typeof site.value].trim();
    if (key === "name" && !value) {
      showNotice("warn", "站点名称不能为空");
      return;
    }
    if (value.length > limit) {
      showNotice("warn", `字段过长（上限 ${limit} 字）`);
      return;
    }
  }
  siteSaving.value = true;
  try {
    site.value = await saveSite({
      name: site.value.name.trim(),
      hours: site.value.hours.trim(),
      addr: site.value.addr.trim(),
      phone: site.value.phone.trim(),
    });
    siteLoaded.value = true;
    window.dispatchEvent(new CustomEvent("site-name-changed", { detail: site.value.name }));
    const d = new Date();
    const pad = (n: number) => String(n).padStart(2, "0");
    siteSavedAt.value = `${pad(d.getHours())}:${pad(d.getMinutes())}`;
    showNotice("success", "站点信息已保存，小程序即时生效");
  } catch {
    showNotice("error", "保存失败，请稍后重试");
  } finally {
    siteSaving.value = false;
  }
}

/* ---------- 问一问引擎（0.13.0：主备自动降级，key 在服务器 .env 不落库） ---------- */
type Provider = "minimax" | "deepseek" | "rule";

const llm = ref<LlmSettings | null>(null);
const llmSaving = ref(false);
const llmSavedAt = ref("");
const llmLoadError = ref("");
const suggestMap = ref<Record<string, string[]>>({});
const suggestLoading = ref(false);
const suggestError = ref("");
const suggestExpanded = ref(true);
const hasAnySuggest = computed(() => Object.values(suggestMap.value).some((arr) => arr.length > 0));

const PROVIDER_OPTIONS: { value: Provider; label: string }[] = [
  { value: "minimax", label: "MiniMax" },
  { value: "deepseek", label: "DeepSeek" },
  { value: "rule", label: "关闭 AI（按关键词报价）" },
];

const otherProvider = computed<Provider>(() =>
  llm.value && llm.value.llm_provider === "deepseek" ? "minimax" : "deepseek",
);

function providerDisabled(value: Provider): boolean {
  if (!llm.value) return true;
  if (value === "rule") return false;
  return value === "minimax" ? !llm.value.minimax_configured : !llm.value.deepseek_configured;
}

async function loadLlm() {
  try {
    llm.value = await fetchLlmSettings();
    llmLoadError.value = "";
  } catch {
    llmLoadError.value = "引擎配置加载失败，请确认后端已启动";
  }
}

async function onRefreshModels() {
  if (!llm.value || suggestLoading.value) return;
  suggestLoading.value = true;
  suggestError.value = "";
  // F7b：两家独立获取、互不全成全败——MiniMax 故障时 DeepSeek 的有效结果仍保留
  const next: Record<string, string[]> = { ...suggestMap.value };
  let okCount = 0;
  const failed: string[] = [];
  await Promise.all((["minimax", "deepseek"] as const).map(async (p) => {
    const configured = p === "minimax" ? llm.value!.minimax_configured : llm.value!.deepseek_configured;
    if (!configured) return;
    try {
      next[p] = await fetchLlmModels(p, true); // 手动刷新旁路 24h 缓存（F7）
      okCount += 1;
    } catch {
      failed.push(p === "minimax" ? "MiniMax" : "DeepSeek");
    }
  }));
  suggestMap.value = next;
  if (okCount > 0) suggestExpanded.value = true;
  if (okCount === 0 && failed.length === 0) {
    suggestError.value = "服务器还没配好 AI 密钥，暂时无法获取推荐型号";
  } else if (failed.length) {
    suggestError.value = `${failed.join("、")} 模型列表获取失败（官方接口不可达？），其余结果已保留，可稍后重试`;
  }
  suggestLoading.value = false;
}

function onProviderChange() {
  // F5：模型名按供应商绑定——切换主用后旧模型名会发给错误的对方（主备互换供应商）。
  // 切换即清空双槽，让用户按 chips 重选；留空 = 默认最新，语义安全
  if (llm.value) {
    llm.value.llm_primary_model = "";
    llm.value.llm_backup_model = "";
  }
}

async function onSaveLlm() {
  if (!llm.value || llmSaving.value) return;
  llmSaving.value = true;
  try {
    llm.value = await saveLlmSettings({
      ...llm.value,
      llm_primary_model: llm.value.llm_primary_model.trim(),
      llm_backup_model: llm.value.llm_backup_model.trim(),
    });
    const d = new Date();
    const pad = (n: number) => String(n).padStart(2, "0");
    llmSavedAt.value = `${pad(d.getHours())}:${pad(d.getMinutes())}`;
    showNotice("success", "引擎配置已保存，即时生效");
  } catch (err) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
    showNotice("error", typeof detail === "string" ? detail.replace(/API\s*key/gi, "AI 密钥") : "保存失败，请稍后重试");
  } finally {
    llmSaving.value = false;
  }
}

/* ---------- 品类管理 ---------- */
const items = ref<CategoryItem[]>([]);
const catLoading = ref(false);
const catLoadError = ref(false);

const parents = computed(() => items.value.filter((i) => i.parent_id === null));
const groups = computed(() => {
  const byParent = new Map<number | null, { parent: CategoryItem | null; children: CategoryItem[] }>();
  for (const p of parents.value) byParent.set(p.id, { parent: p, children: [] });
  const orphans: CategoryItem[] = [];
  for (const item of items.value) {
    if (item.parent_id === null) continue;
    const g = byParent.get(item.parent_id);
    if (g) g.children.push(item);
    else orphans.push(item);
  }
  const list = parents.value.map((p) => byParent.get(p.id)!);
  if (orphans.length) list.push({ parent: null, children: orphans });
  return list;
});

function applyList(body: { items: CategoryItem[] }) {
  items.value = body.items;
}

async function loadCategories() {
  catLoading.value = true;
  catLoadError.value = false;
  try {
    applyList(await fetchCategoryList());
  } catch {
    catLoadError.value = true;
    items.value = [];
  } finally {
    catLoading.value = false;
  }
}

function errText(e: unknown): string {
  const detail = (e as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
  if (typeof detail === "string") return detail;
  return "操作失败，请稍后重试";
}

/* 系统内置品类（如「混装暂存」）：后端拒绝改名/改型/删除，前端只展示不开放操作 */
function isSystemItem(item: CategoryItem | null): boolean {
  return !!item && (item.is_system === true || item.name === "混装暂存");
}

/* 编辑弹窗：改名 + 计价方式（大类仅改名） */
const editing = ref<CategoryItem | null>(null);
const eName = ref("");
const eMode = ref<"weight" | "unit">("weight");
const eUnit = ref("kg");
const eUnitOpen = ref(false);
const eSaving = ref(false);
const UNIT_PRESETS = ["台", "个", "件", "只", "捆"];

function displayUnit(item: CategoryItem): string {
  return item.unit || (item.pricing_type === "unit" ? "台" : "kg");
}

function openEdit(item: CategoryItem) {
  editing.value = item;
  eName.value = item.name;
  eMode.value = item.pricing_type;
  eUnit.value = displayUnit(item);
  eUnitOpen.value = false;
}

function onEditModeSwitch(mode: "weight" | "unit") {
  eMode.value = mode;
  eUnit.value = mode === "weight" ? "kg" : (eUnit.value === "kg" ? "台" : eUnit.value);
  eUnitOpen.value = false;
}

function pickUnitOption(target: "edit" | "add", u: string) {
  if (target === "edit") {
    eUnit.value = u;
    eUnitOpen.value = false;
  } else {
    aUnit.value = u;
    aUnitOpen.value = false;
  }
}

function onUnitListboxKey(e: KeyboardEvent, target: "edit" | "add") {
  const isOpen = target === "edit" ? eUnitOpen : aUnitOpen;
  if (e.key === "ArrowDown" || e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    isOpen.value = true;
    return;
  }
  if (e.key === "Escape") isOpen.value = false;
}

function closeEdit() {
  if (!eSaving.value) editing.value = null;
}

async function confirmEdit() {
  if (!editing.value) return;
  const name = eName.value.trim();
  if (!name) {
    showNotice("warn", "品类名称不能为空");
    return;
  }
  if (name.length > 20) {
    showNotice("warn", "品类名称过长（上限 20 字）");
    return;
  }
  let unitTrim = "";
  if (isLeafUnitTarget(editing.value)) {
    unitTrim = eMode.value === "weight" ? "kg" : eUnit.value.trim();
    if (!unitTrim || unitTrim.length > 4) {
      showNotice("warn", "按件计价单位需为 1–4 个字，如 台、个、件、只、捆");
      return;
    }
  }
  const payload: { name?: string; pricing_type?: "weight" | "unit"; unit?: string } = {};
  if (name !== editing.value.name) payload.name = name;
  const isLeaf = editing.value.parent_id !== null;
  const modeChanged = isLeaf && eMode.value !== editing.value.pricing_type;
  if (modeChanged) payload.pricing_type = eMode.value;
  if (isLeaf) {
    if (eMode.value === "unit" && (unitTrim !== displayUnit(editing.value) || modeChanged)) payload.unit = unitTrim;
  }
  if (Object.keys(payload).length === 0) {
    editing.value = null;
    return;
  }
  eSaving.value = true;
  try {
    await updateCategory(editing.value.id, payload);
    try {
      applyList(await fetchCategoryList());
    } catch {
      // 写入已提交：列表刷新失败不掩盖成功、不关不掉弹窗（重试会撞 422 同名检查）
    }
    editing.value = null;
    showNotice("success", "品类已更新");
  } catch (e) {
    showNotice("error", errText(e));
  } finally {
    eSaving.value = false;
  }
}

/* 添加弹窗：可建大类，或在大类下建叶子 */
const adding = ref(false);
const aName = ref("");
const aCat = ref<number | "new">("new");
const aParentName = ref("");
const aMode = ref<"weight" | "unit">("weight");
const aUnit = ref("台");
const aUnitOpen = ref(false);
const aSaving = ref(false);

function isLeafUnitTarget(item: CategoryItem | null): boolean {
  return item !== null && item.parent_id !== null;
}

function openAdd() {
  aName.value = "";
  aCat.value = parents.value.length ? parents.value[0].id : "new";
  aParentName.value = "";
  aMode.value = "weight";
  aUnit.value = "台";
  aUnitOpen.value = false;
  adding.value = true;
}

function closeAdd() {
  if (!aSaving.value) adding.value = false;
}

async function confirmAdd() {
  const name = aName.value.trim();
  const parentName = aParentName.value.trim();
  if (aCat.value === "new") {
    if (!parentName) {
      showNotice("warn", "请输入新大类名称");
      return;
    }
    if (parentName.length > 20) {
      showNotice("warn", "大类名称过长（上限 20 字）");
      return;
    }
  } else if (!name) {
    showNotice("warn", "请输入品类名称");
    return;
  }
  if (aCat.value !== "new" && name.length > 20) {
    showNotice("warn", "品类名称过长（上限 20 字）");
    return;
  }
  if (aCat.value !== "new" && aMode.value === "unit") {
    const u = aUnit.value.trim();
    if (!u || u.length > 4) {
      showNotice("warn", "按件计价单位需为 1–4 个字，如 台、个、件、只、捆");
      return;
    }
  }
  aSaving.value = true;
  try {
    if (aCat.value === "new") {
      await createCategory({ name: parentName });
    } else {
      await createCategory({
        name,
        parent_id: aCat.value,
        pricing_type: aMode.value,
        unit: aMode.value === "weight" ? "kg" : aUnit.value.trim(),
      });
    }
    try {
      applyList(await fetchCategoryList());
    } catch {
      // 写入已提交：列表刷新失败不掩盖成功（重试会撞 422 同名检查）
    }
    adding.value = false;
    showNotice("success", "品类已添加");
  } catch (e) {
    showNotice("error", errText(e));
  } finally {
    aSaving.value = false;
  }
}

/* 删除：无引用才可删，二次确认 */
const deleting = ref<CategoryItem | null>(null);
const dSaving = ref(false);

function delTip(item: CategoryItem): string {
  if (item.parent_id === null && item.child_count > 0) return `大类下还有 ${item.child_count} 个品类，需先删除`;
  if (item.has_refs) return "品类已被价目、订单或库存流水引用，不可删除";
  return "";
}

function openDelete(item: CategoryItem) {
  deleting.value = item;
}

function closeDelete() {
  if (!dSaving.value) deleting.value = null;
}

async function confirmDelete() {
  if (!deleting.value) return;
  dSaving.value = true;
  try {
    await deleteCategory(deleting.value.id);
    try {
      applyList(await fetchCategoryList());
    } catch {
      // 写入已提交：列表刷新失败不掩盖成功
    }
    deleting.value = null;
    showNotice("success", "品类已删除");
  } catch (e) {
    showNotice("error", errText(e));
    try {
      applyList(await fetchCategoryList());
    } catch { /* 保持现状 */ }
  } finally {
    dSaving.value = false;
  }
}

defineExpose({ site, items, groups, editing, eName, adding, aName, deleting });

onMounted(() => {
  loadSite();
  loadCategories();
  loadLlm();
});
</script>

<template>
  <div class="settings-page">
    <div class="settings-body">
      <div class="settings-tabs" role="tablist" aria-label="设置分区">
        <button type="button" role="tab" id="tab-site" class="settings-tab" :class="{ on: activeTab === 'site' }" :aria-selected="activeTab === 'site'" aria-controls="sec-site" data-test="tab-site" @click="selectTab('site')" @keydown="onTabKeydown($event, 0)">站点信息</button>
        <button type="button" role="tab" id="tab-cat" class="settings-tab" :class="{ on: activeTab === 'cat' }" :aria-selected="activeTab === 'cat'" aria-controls="sec-cat" data-test="tab-cat" @click="selectTab('cat')" @keydown="onTabKeydown($event, 1)">品类管理</button>
        <button type="button" role="tab" id="tab-llm" class="settings-tab" :class="{ on: activeTab === 'llm' }" :aria-selected="activeTab === 'llm'" aria-controls="sec-llm" data-test="tab-llm" @click="selectTab('llm')" @keydown="onTabKeydown($event, 2)">引擎配置</button>
        <button type="button" role="tab" id="tab-acct" class="settings-tab" :class="{ on: activeTab === 'acct' }" :aria-selected="activeTab === 'acct'" aria-controls="sec-acct" data-test="tab-acct" @click="selectTab('acct')" @keydown="onTabKeydown($event, 3)">账号安全</button>
      </div>

      <div v-if="notice" class="settings-notice" :class="'is-' + notice.type" role="status" data-test="settings-notice">
        <span>{{ notice.text }}</span>
        <button type="button" class="notice-close" aria-label="关闭提示" @click="closeNotice">×</button>
      </div>

      <!-- 站点信息（原型「站长账号」按裁定改造：单例四字段表单） -->
      <section id="sec-site" v-show="activeTab === 'site'" role="tabpanel" aria-labelledby="tab-site" class="settings-card d-card" data-test="sec-site">
        <div class="card-head">站点信息</div>
        <div class="site-form site-grid">
          <label class="site-row">
            <span class="site-label">站点名称</span>
            <input v-model="site.name" class="site-input" :disabled="!siteLoaded || siteSaving" placeholder="仓笑" />
          </label>
          <label class="site-row">
            <span class="site-label">营业时间</span>
            <input v-model="site.hours" class="site-input" :disabled="!siteLoaded || siteSaving" placeholder="周一至周日 8:30–19:30" />
          </label>
          <div class="site-field-block">
            <label class="site-row">
              <span class="site-label">站点地址</span>
              <input v-model="site.addr" class="site-input" :disabled="!siteLoaded || siteSaving" placeholder="门店详细地址" />
            </label>
          </div>
          <div class="site-field-block">
            <label class="site-row phone-row">
              <span class="site-label">联系电话</span>
              <div class="site-input-wrap">
                <input v-model="site.phone" class="site-input" :disabled="!siteLoaded || siteSaving" placeholder="选填，如 027-86881234 或手机号" />
                <div class="field-help phone-hint">保存后小程序可一键拨打</div>
              </div>
            </label>
          </div>
          <div class="site-actions">
            <button class="btn-save" :disabled="!siteLoaded || siteSaving" @click="onSaveSite">
              {{ siteSaving ? "保存中…" : "保存站点信息" }}
            </button>
            <span v-if="siteSavedAt" class="site-hint">已保存 {{ siteSavedAt }}，小程序即时生效</span>
          </div>
        </div>
      </section>

      <!-- 品类管理（大类分组 + modeTag + 添加品类；系统内置品类只读） -->
      <section id="sec-cat" v-show="activeTab === 'cat'" role="tabpanel" aria-labelledby="tab-cat" class="settings-card d-card" data-test="sec-cat">
        <div class="card-head">品类管理</div>
        <div v-if="catLoadError" class="state">品类加载失败，请确认后端已启动</div>
        <div v-else class="cat-table">
          <div v-if="catLoading" class="loading-row">品类加载中…</div>
          <template v-for="(g, gi) in groups" :key="g.parent ? g.parent.id : `orphan-${gi}`">
            <div class="cat-row">
              <span class="cat-row-name">{{ g.parent ? g.parent.name : "未分组" }}</span>
              <span v-if="g.parent && isSystemItem(g.parent)" class="sys-tag">系统内置</span>
              <span v-else-if="g.parent" class="cat-row-ops">
                <button class="cat-op-btn" @click="openEdit(g.parent)">编辑</button>
                <button
                  class="cat-op-btn cat-del-btn"
                  :disabled="g.parent.has_refs"
                  :title="delTip(g.parent) || '删除该大类'"
                  @click="openDelete(g.parent)"
                >删除</button>
              </span>
            </div>
            <div v-for="item in g.children" :key="item.id" class="tr">
              <span class="c-name">{{ item.name }}</span>
              <span class="c-mode">
                <span class="mode-tag">{{ item.pricing_type === "unit" ? "按件" : "按重" }} · {{ displayUnit(item) }}</span>
              </span>
              <span v-if="isSystemItem(item)" class="c-op"><span class="sys-tag">系统内置</span></span>
              <span v-else class="c-op">
                <button class="cat-op-btn" @click="openEdit(item)">编辑</button>
                <button
                  class="cat-op-btn cat-del-btn"
                  :disabled="item.has_refs"
                  :title="delTip(item) || '删除该品类'"
                  @click="openDelete(item)"
                >删除</button>
              </span>
            </div>
            <div v-if="g.children.length === 0" class="tr tr-empty">该大类下暂无品类，可添加或删除大类</div>
          </template>
          <div v-if="!catLoading && items.length === 0" class="state">暂无品类，点击下方按钮添加</div>
        </div>
        <button class="add-btn" @click="openAdd">添加品类</button>
      </section>

      <!-- 问一问引擎（0.13.0：主用供应商选定后另一家自动为备；key 在服务器 .env） -->
      <section id="sec-llm" v-show="activeTab === 'llm'" role="tabpanel" aria-labelledby="tab-llm" class="settings-card d-card" data-test="sec-llm">
        <div class="card-head">问一问引擎</div>
        <div v-if="llmLoadError" class="state">{{ llmLoadError }}</div>
        <div v-else-if="llm" class="site-form">
          <div class="site-row">
            <span class="site-label">引擎</span>
            <div class="radio-row">
              <label
                v-for="opt in PROVIDER_OPTIONS"
                :key="opt.value"
                class="radio-item"
                :class="{ 'radio-item-off': providerDisabled(opt.value) }"
              >
                <input
                  v-model="llm.llm_provider"
                  type="radio"
                  class="radio-native"
                  name="llm-provider"
                  :value="opt.value"
                  :disabled="providerDisabled(opt.value) || llmSaving"
                  @change="onProviderChange"
                />
                <span class="radio-dot" :class="{ 'radio-dot-on': llm.llm_provider === opt.value }">
                  <span v-if="llm.llm_provider === opt.value" class="radio-inner"></span>
                </span>
                <span class="radio-text">{{ opt.label }}</span>
              </label>
            </div>
          </div>
          <label class="site-row">
            <span class="site-label">主用模型</span>
            <input
              v-model="llm.llm_primary_model"
              class="site-input"
              :disabled="llm.llm_provider === 'rule' || llmSaving"
              placeholder="默认（自动选择）"
            />
          </label>
          <label class="site-row">
            <span class="site-label">备用模型</span>
            <input
              v-model="llm.llm_backup_model"
              class="site-input"
              :disabled="llm.llm_provider === 'rule' || llmSaving"
              placeholder="默认（自动选择）"
            />
          </label>
          <div v-if="llm.llm_provider !== 'rule' && hasAnySuggest" class="suggest-box">
            <button
              type="button"
              class="suggest-toggle"
              :aria-expanded="suggestExpanded"
              aria-controls="model-suggest-list"
              @click="suggestExpanded = !suggestExpanded"
            >
              <span>可选型号参考（点一下填入）</span>
              <span class="suggest-arrow">{{ suggestExpanded ? "收起" : "展开" }}</span>
            </button>
            <div v-if="suggestExpanded" id="model-suggest-list" class="suggest-body">
              <div v-if="(suggestMap[llm.llm_provider] ?? []).length" class="suggest-line">
                <span class="suggest-k">主用可选</span>
                <div class="chip-row">
                  <button
                    v-for="m in suggestMap[llm.llm_provider] ?? []"
                    :key="m"
                    type="button"
                    class="chip"
                    @click="llm && (llm.llm_primary_model = m)"
                  >{{ m }}</button>
                </div>
              </div>
              <div v-if="(suggestMap[otherProvider] ?? []).length" class="suggest-line">
                <span class="suggest-k">备用可选</span>
                <div class="chip-row">
                  <button
                    v-for="m in suggestMap[otherProvider] ?? []"
                    :key="m"
                    type="button"
                    class="chip"
                    @click="llm && (llm.llm_backup_model = m)"
                  >{{ m }}</button>
                </div>
              </div>
            </div>
          </div>
          <div class="site-row">
            <span class="site-label label-nowrap">自动跟随最新</span>
            <label class="switch-row">
              <input
                v-model="llm.llm_auto_refresh"
                type="checkbox"
                class="radio-native"
                :disabled="llm.llm_provider === 'rule' || llmSaving"
              />
              <span class="switch-dot" :class="{ 'switch-dot-on': llm.llm_auto_refresh }"></span>
              <span class="switch-text">每次问答自动获取最新型号</span>
            </label>
          </div>
          <div class="site-row">
            <span class="site-label">密钥状态</span>
            <span class="llm-keys">
              MiniMax：{{ llm.minimax_configured ? "已配置" : "未配置" }} ·
              DeepSeek：{{ llm.deepseek_configured ? "已配置" : "未配置" }}
            </span>
          </div>
          <div class="site-actions">
            <button class="mini-btn llm-refresh-btn" :disabled="suggestLoading" @click="onRefreshModels">
              {{ suggestLoading ? "获取中…" : "刷新可选型号" }}
            </button>
            <button class="btn-save" :disabled="llmSaving" @click="onSaveLlm">
              {{ llmSaving ? "保存中…" : "保存引擎配置" }}
            </button>
            <span v-if="llmSavedAt" class="site-hint">已保存 {{ llmSavedAt }}，即时生效</span>
          </div>
          <div v-if="suggestError" class="llm-suggest-error">{{ suggestError }}</div>
        </div>
      </section>

      <section id="sec-acct" v-show="activeTab === 'acct'" role="tabpanel" aria-labelledby="tab-acct" class="settings-card d-card" data-test="sec-acct">
        <div class="card-head">修改登录密码</div>
        <div class="site-form acct-form">
          <label class="site-row">
            <span class="site-label">当前密码</span>
            <input v-model="pwdOld" type="password" class="pwd-input" autocomplete="current-password" aria-label="当前密码" />
          </label>
          <label class="site-row">
            <span class="site-label">新密码</span>
            <input v-model="pwdNew" type="password" class="pwd-input" autocomplete="new-password" aria-label="新密码" placeholder="至少 8 位" />
          </label>
          <label class="site-row">
            <span class="site-label">确认新密码</span>
            <input v-model="pwdConfirm" type="password" class="pwd-input" autocomplete="new-password" aria-label="确认新密码" @keyup.enter="onChangePassword" />
          </label>
          <div class="site-actions">
            <button type="button" class="btn-save pwd-submit" :disabled="pwdSaving" @click="onChangePassword">
              {{ pwdSaving ? "提交中…" : "修改密码" }}
            </button>
            <span class="field-help">改后需用新密码重新登录</span>
          </div>
        </div>
      </section>
    </div>

    <!-- 编辑品类弹窗 -->
    <div v-if="editing" class="modal-overlay" @click="closeEdit">
      <div class="modal-box" @click.stop>
        <div class="modal-title">编辑品类 · {{ editing.name }}</div>
        <div class="modal-label">品类名称</div>
        <input v-model="eName" class="modal-input" :disabled="eSaving" @keyup.enter="confirmEdit" />
        <template v-if="editing.parent_id !== null">
          <div class="modal-label">计价方式</div>
          <div class="radio-row">
            <label class="radio-item">
              <input :checked="eMode === 'weight'" type="radio" class="radio-native" name="edit-mode" value="weight" :disabled="eSaving" @change="onEditModeSwitch('weight')" />
              <span class="radio-dot" :class="{ 'radio-dot-on': eMode === 'weight' }">
                <span v-if="eMode === 'weight'" class="radio-inner"></span>
              </span>
              <span>按重（kg）</span>
            </label>
            <label class="radio-item">
              <input :checked="eMode === 'unit'" type="radio" class="radio-native" name="edit-mode" value="unit" :disabled="eSaving" @change="onEditModeSwitch('unit')" />
              <span class="radio-dot" :class="{ 'radio-dot-on': eMode === 'unit' }">
                <span v-if="eMode === 'unit'" class="radio-inner"></span>
              </span>
              <span>按件（台）</span>
            </label>
          </div>
          <div class="modal-label">计量单位</div>
          <div v-if="eMode === 'weight'" class="unit-readonly">kg（按重计价固定为公斤）</div>
          <div v-else class="unit-picker">
            <div class="unit-listbox-wrap">
              <button
                type="button"
                class="unit-listbox-btn"
                aria-haspopup="listbox"
                :aria-expanded="eUnitOpen"
                aria-label="选择计价单位"
                :disabled="eSaving"
                @click="eUnitOpen = !eUnitOpen"
                @keydown="onUnitListboxKey($event, 'edit')"
              >
                <span>当前单位：<b>{{ eUnit }}</b></span>
                <span class="unit-caret">▾</span>
              </button>
              <ul v-if="eUnitOpen" class="unit-listbox" role="listbox" aria-label="计价单位选项">
                <li
                  v-for="u in UNIT_PRESETS"
                  :key="u"
                  role="option"
                  :aria-selected="eUnit === u"
                  class="unit-option"
                  :class="{ 'unit-option-on': eUnit === u }"
                  tabindex="0"
                  @click="pickUnitOption('edit', u)"
                  @keydown.enter.prevent="pickUnitOption('edit', u)"
                  @keydown.space.prevent="pickUnitOption('edit', u)"
                >{{ u }}<span v-if="eUnit === u" class="unit-check">✓</span></li>
              </ul>
            </div>
            <input
              v-model="eUnit"
              class="unit-custom-input"
              type="text"
              maxlength="4"
              placeholder="或自填单位（≤4 字）"
              aria-label="自填计价单位"
              :disabled="eSaving"
            />
          </div>
          <div class="modal-note">修改计价方式或单位会同步今日价目，历史单据快照不变</div>
        </template>
        <div class="modal-btn-row">
          <button class="modal-btn modal-btn-ok" :disabled="eSaving" @click="confirmEdit">保存</button>
          <button class="modal-btn modal-btn-cancel" :disabled="eSaving" @click="closeEdit">取消</button>
        </div>
      </div>
    </div>

    <!-- 添加品类弹窗 -->
    <div v-if="adding" class="modal-overlay" @click="closeAdd">
      <div class="modal-box" @click.stop>
        <div class="modal-title">添加品类</div>
        <div class="modal-label">所属大类</div>
        <div class="radio-row">
          <label v-for="p in parents" :key="p.id" class="radio-item">
            <input v-model="aCat" type="radio" class="radio-native" name="add-parent" :value="p.id" :disabled="aSaving" />
            <span class="radio-dot" :class="{ 'radio-dot-on': aCat === p.id }">
              <span v-if="aCat === p.id" class="radio-inner"></span>
            </span>
            <span>{{ p.name }}</span>
          </label>
          <label class="radio-item">
            <input v-model="aCat" type="radio" class="radio-native" name="add-parent" value="new" :disabled="aSaving" />
            <span class="radio-dot" :class="{ 'radio-dot-on': aCat === 'new' }">
              <span v-if="aCat === 'new'" class="radio-inner"></span>
            </span>
            <span>新建大类</span>
          </label>
        </div>
        <template v-if="aCat === 'new'">
          <div class="modal-label">新大类名称</div>
          <input v-model="aParentName" class="modal-input" placeholder="如：电器" :disabled="aSaving" @keyup.enter="confirmAdd" />
          <div class="modal-note">仅创建大类；大类下的品类请创建后再添加</div>
        </template>
        <template v-else>
          <div class="modal-label">品类名称</div>
          <input v-model="aName" class="modal-input" placeholder="如：不锈钢" :disabled="aSaving" @keyup.enter="confirmAdd" />
          <div class="modal-label">计价方式</div>
          <div class="radio-row">
            <label class="radio-item">
              <input v-model="aMode" type="radio" class="radio-native" name="add-mode" value="weight" :disabled="aSaving" />
              <span class="radio-dot" :class="{ 'radio-dot-on': aMode === 'weight' }">
                <span v-if="aMode === 'weight'" class="radio-inner"></span>
              </span>
              <span>按重（kg）</span>
            </label>
            <label class="radio-item">
              <input v-model="aMode" type="radio" class="radio-native" name="add-mode" value="unit" :disabled="aSaving" @change="aUnitOpen = false" />
              <span class="radio-dot" :class="{ 'radio-dot-on': aMode === 'unit' }">
                <span v-if="aMode === 'unit'" class="radio-inner"></span>
              </span>
              <span>按件（台/个…）</span>
            </label>
          </div>
          <template v-if="aMode === 'unit'">
            <div class="modal-label">计量单位</div>
            <div class="unit-picker">
              <div class="unit-listbox-wrap">
                <button
                  type="button"
                  class="unit-listbox-btn"
                  aria-haspopup="listbox"
                  :aria-expanded="aUnitOpen"
                  aria-label="选择新分类计价单位"
                  :disabled="aSaving"
                  @click="aUnitOpen = !aUnitOpen"
                  @keydown="onUnitListboxKey($event, 'add')"
                >
                  <span>当前单位：<b>{{ aUnit }}</b></span>
                  <span class="unit-caret">▾</span>
                </button>
                <ul v-if="aUnitOpen" class="unit-listbox" role="listbox" aria-label="新分类计价单位选项">
                  <li
                    v-for="u in UNIT_PRESETS"
                    :key="u"
                    role="option"
                    :aria-selected="aUnit === u"
                    class="unit-option"
                    :class="{ 'unit-option-on': aUnit === u }"
                    tabindex="0"
                    @click="pickUnitOption('add', u)"
                    @keydown.enter.prevent="pickUnitOption('add', u)"
                  >{{ u }}<span v-if="aUnit === u" class="unit-check">✓</span></li>
                </ul>
              </div>
              <input v-model="aUnit" class="unit-custom-input" type="text" maxlength="4" placeholder="或自填（≤4 字）" aria-label="自填新分类单位" :disabled="aSaving" />
            </div>
          </template>
        </template>
        <div class="modal-btn-row">
          <button class="modal-btn modal-btn-ok" :disabled="aSaving" @click="confirmAdd">添加</button>
          <button class="modal-btn modal-btn-cancel" :disabled="aSaving" @click="closeAdd">取消</button>
        </div>
      </div>
    </div>

    <!-- 删除确认弹窗 -->
    <div v-if="deleting" class="modal-overlay" @click="closeDelete">
      <div class="modal-box" @click.stop>
        <div class="modal-title">删除品类 · {{ deleting.name }}</div>
        <div class="modal-note modal-warning">删除后不可恢复。仅无引用（无价目、订单、库存流水及子品类）的品类可删除。</div>
        <div class="modal-btn-row">
          <button class="modal-btn modal-btn-danger" :disabled="dSaving" @click="confirmDelete">确认删除</button>
          <button class="modal-btn modal-btn-cancel" :disabled="dSaving" @click="closeDelete">取消</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* Golden 圆角卡片风：d-topbar 页头 + 分区 d-card + 锚点快捷跳转 + 自绘状态条 */
.settings-page {
  background: var(--paper);
  min-height: 100%;
  color: var(--ink);
}

.settings-body { padding: 18px 24px 32px; display: flex; flex-direction: column; gap: 16px; }
.settings-card { padding: 16px 18px; scroll-margin-top: 12px; }
.card-head { font-size: 15px; font-weight: 700; margin-bottom: 10px; }

.settings-tabs {
  display: inline-flex; align-self: flex-start; gap: 4px; flex-wrap: wrap;
  background: var(--surface-soft); border: 1px solid var(--line-soft);
  border-radius: 12px; padding: 4px;
}
.settings-tab {
  min-height: 40px; padding: 0 24px; border-radius: 9px;
  border: 1px solid transparent; background: transparent;
  color: var(--ink-2); font-size: 14px; font-weight: 500; cursor: pointer;
}
.settings-tab:hover { color: var(--pine); }
.settings-tab.on {
  background: #ffffff; color: var(--pine); font-weight: 700;
  border-color: var(--line-soft); box-shadow: 0 2px 6px rgba(26, 26, 24, 0.06);
}
.settings-tab:focus-visible { outline: 2px solid var(--pine); outline-offset: -2px; }
.site-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px 28px; }
.site-grid .site-field-block,
.site-grid .site-actions { grid-column: 1 / -1; }
@media (max-width: 900px) {
  .site-grid { grid-template-columns: minmax(0, 1fr); }
}

.settings-notice {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  border-radius: 10px;
  padding: 10px 14px;
  font-size: 13px;
  line-height: 1.5;
}
.settings-notice.is-success { background: var(--pine-tint); color: var(--pine-deep); border: 1px solid rgba(47, 93, 58, 0.18); }
.settings-notice.is-error { background: var(--danger-bg); color: var(--danger); border: 1px solid rgba(168, 55, 43, 0.28); }
.settings-notice.is-warn { background: var(--ochre-bg); color: #6d5015; border: 1px solid rgba(160, 120, 30, 0.25); }
.notice-close {
  border: none;
  background: transparent;
  cursor: pointer;
  font-size: 14px;
  line-height: 1;
  padding: 4px;
  color: inherit;
}

.loading-row { padding: 14px 0; font-size: 13px; color: var(--ink-3); }

.cat-op-btn {
  height: 36px;
  min-width: 64px;
  padding: 0 14px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--line);
  background: #fff;
  color: var(--ink);
  font-size: 13px;
  border-radius: 9px;
  cursor: pointer;
  box-sizing: border-box;
}
.cat-op-btn:hover:not(:disabled) { border-color: var(--ink-3); }
.cat-op-btn:disabled { opacity: 0.45; cursor: not-allowed; }
/* 可点删除：柔和红描边；禁用（有引用守卫）：中性灰，绝不呈现「红字红框像禁用」 */
.cat-del-btn {
  border-color: rgba(168, 55, 43, 0.4);
  color: var(--danger);
  background: #fff;
}
.cat-del-btn:disabled {
  border-color: var(--line);
  color: var(--ink-3);
  background: var(--surface-soft);
  opacity: 1;
}
.sys-tag {
  display: inline-flex;
  align-items: center;
  min-height: 28px;
  padding: 0 10px;
  border-radius: var(--r-pill);
  background: var(--surface-soft);
  color: var(--ink-3);
  font-size: 12px;
}

.unit-picker { display: flex; flex-direction: column; gap: 10px; margin-top: 6px; }
.unit-listbox-wrap { position: relative; }
.unit-listbox-btn {
  width: 100%;
  height: 40px;
  padding: 0 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: #fff;
  color: var(--ink);
  font-size: 14px;
  cursor: pointer;
}
.unit-listbox-btn:focus-visible { outline: 2px solid var(--pine); outline-offset: 2px; }
.unit-caret { color: var(--ink-3); }
.unit-listbox {
  position: absolute;
  top: 44px;
  left: 0;
  right: 0;
  z-index: 5;
  margin: 0;
  padding: 4px;
  list-style: none;
  background: #fff;
  border: 1px solid var(--line);
  border-radius: 10px;
  box-shadow: 0 8px 24px rgba(26, 26, 24, 0.12);
}
.unit-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 36px;
  padding: 0 10px;
  border-radius: 7px;
  font-size: 14px;
  cursor: pointer;
}
.unit-option:hover, .unit-option:focus-visible { background: var(--surface-soft); outline: none; }
.unit-option-on { background: var(--pine-tint); color: var(--pine); font-weight: 600; }
.unit-check { font-weight: 700; }
.unit-custom-input {
  height: 40px;
  padding: 0 12px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  font-size: 13px;
  color: var(--ink);
  background: #fff;
  outline: none;
}
.unit-custom-input:focus { border-color: var(--pine); }
.unit-readonly {
  margin-top: 6px;
  padding: 9px 12px;
  border-radius: 9px;
  background: var(--surface-soft);
  color: var(--ink-2);
  font-size: 13px;
}

.field-help { font-size: 12px; color: var(--ink-3); line-height: 1.5; }
.acct-form { max-width: 520px; }
.phone-hint { margin-top: 6px; padding-bottom: 2px; }
.site-input-wrap , .pwd-input-wrap { flex: 1; min-width: 0; }
.site-input-wrap .site-input , .pwd-input-wrap .pwd-input { width: 100%; flex: none; box-sizing: border-box; }
.phone-row { align-items: flex-start; }
.phone-row .site-label { line-height: 38px; }
.label-nowrap { width: 104px; white-space: nowrap; }
.mini-btn.llm-refresh-btn { height: 44px; padding: 0 20px; font-size: 14px; border-radius: var(--radius-control); border-color: var(--line); color: var(--ink); background: #fff; letter-spacing: 0.04em; }

.state {
  margin: 8px 0;
  font-size: 14px;
  color: var(--ink-soft);
}

.cat-table {
  margin-top: 4px;
}

/* 大类行：浅纸绿底 + 圆角 + 字重 600，与子行白底缩进形成层级 */
.cat-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  background: #f1f4ee;
  border-radius: var(--r-sm);
  font-size: 14px;
  font-weight: 600;
  color: var(--ink);
  padding: 10px 12px;
  margin-top: 8px;
}

.cat-row-ops {
  display: flex;
  gap: 8px;
  font-weight: 400;
}

.tr {
  display: flex;
  align-items: center;
  min-height: 48px;
  padding: 4px 0 4px 20px;
  border-bottom: 1px solid var(--hairline-soft);
  font-size: 14px;
}

.tr-empty {
  min-height: 40px;
  color: var(--ink-soft);
  font-size: 13px;
}

.c-name {
  flex: 2;
  min-width: 0;
}

.c-mode {
  width: 140px;
  flex-shrink: 0;
}

.mode-tag {
  display: inline-flex;
  align-items: center;
  height: 26px;
  padding: 0 10px;
  border: 1px solid var(--hairline);
  font-size: 12px;
  color: var(--ink-soft);
  letter-spacing: 0.1em;
  border-radius: var(--radius-control);
}

.c-op {
  width: 152px;
  flex-shrink: 0;
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

.op-btn {
  height: 44px;
  padding: 0 14px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--ink);
  color: var(--ink);
  font-size: 14px;
  letter-spacing: 0.1em;
  background: transparent;
  border-radius: var(--radius-control);
  cursor: pointer;
  transition: color 40ms ease-out, background-color 100ms ease-out;
}

.op-btn:active {
  background: var(--ink);
  color: var(--paper);
}

.op-btn:disabled {
  opacity: 0.5;
  cursor: default;
}

.op-btn-danger {
  border-color: var(--error);
  color: var(--error);
}

.op-btn-danger:active {
  background: var(--error);
  color: var(--paper);
}

.mini-btn {
  height: 26px;
  padding: 0 10px;
  display: inline-flex;
  align-items: center;
  border: 1px solid var(--hairline);
  color: var(--ink-soft);
  font-size: 12px;
  letter-spacing: 0.1em;
  background: transparent;
  border-radius: var(--radius-control);
  cursor: pointer;
}

.mini-btn:active {
  background: var(--ink);
  color: var(--paper);
}

.mini-btn:disabled {
  opacity: 0.5;
  cursor: default;
}

.mini-btn-danger {
  border-color: var(--error);
  color: var(--error);
}

.add-btn {
  margin-top: 20px;
  height: 48px;
  padding: 0 28px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--ink);
  color: var(--ink);
  font-size: 14px;
  letter-spacing: 0.2em;
  background: transparent;
  border-radius: var(--radius-control);
  cursor: pointer;
  transition: color 40ms ease-out, background-color 100ms ease-out;
}

.add-btn:active {
  background: var(--ink);
  color: var(--paper);
}

/* 站点信息：原型 accountRow 语言推导 —— 标签 + 下划线输入 + 墨绿实底保存 */
.site-form {
  margin-top: 4px;
}

.site-row {
  display: flex;
  align-items: center;
  gap: 24px;
  min-height: 52px;
  padding: 6px 0;
  font-size: 14px;
  cursor: default;
}

.site-label {
  width: 72px;
  flex-shrink: 0;
  color: var(--ink-soft);
}

/* 实边框输入框：白底 + 主题描边 + 40px 高，与单位 listbox 触发框一致 */
.site-input , .pwd-input {
  flex: 1;
  min-width: 0;
  border: 1px solid var(--line);
  background: #fff;
  border-radius: var(--r-sm);
  padding: 0 12px;
  min-height: 40px;
  box-sizing: border-box;
  font-size: 14px;
  color: var(--ink);
  outline: none;
  font-family: var(--sans);
}

.site-input:focus , .pwd-input:focus {
  border-color: var(--pine);
  box-shadow: 0 0 0 3px rgba(47, 93, 58, 0.12);
}

.site-input::placeholder , .pwd-input::placeholder { color: var(--ink-3); }

.site-input:disabled , .pwd-input:disabled {
  color: var(--ink-3);
  background: var(--surface-soft);
}

.site-actions {
  display: flex;
  align-items: center;
  gap: 18px;
  margin-top: 20px;
}

.btn-save {
  height: 44px;
  padding: 0 24px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--pine);
  color: var(--paper);
  border: none;
  font-size: 14px;
  letter-spacing: 0.15em;
  flex-shrink: 0;
  border-radius: var(--radius-control);
  cursor: pointer;
  transition: filter 100ms ease-out;
}

.btn-save:active {
  filter: brightness(0.92);
}

.btn-save:disabled {
  opacity: 0.6;
  cursor: default;
}

.site-hint {
  font-size: 14px;
  color: var(--pine);
}

/* 弹窗：原型 AdminModal —— 纸白底、墨线框、R2 */
.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(26, 26, 24, 0.32);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 200;
}

.modal-box {
  width: 400px;
  background: var(--paper);
  border: 1px solid var(--ink);
  padding: 24px 28px 28px;
  border-radius: var(--radius-panel);
}

.modal-title {
  font-size: 16px;
  font-weight: 400;
  letter-spacing: 0.12em;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--ink);
}

.modal-label {
  font-size: 12px;
  color: var(--ink-soft);
  letter-spacing: 0.2em;
  margin-top: 20px;
}

.modal-input {
  width: 100%;
  border: none;
  border-bottom: 1px solid var(--hairline);
  background: transparent;
  font-size: 16px;
  padding: 6px 0;
  color: var(--ink);
  margin-top: 4px;
  border-radius: var(--radius-control);
  outline: none;
  box-sizing: border-box;
  font-family: var(--sans);
}

.modal-input:focus {
  border-bottom-color: var(--ink);
}

.modal-note {
  font-size: 12px;
  color: var(--ink-soft);
  margin-top: 10px;
}

.modal-warning {
  margin-top: 16px;
  color: var(--error);
}

.radio-row {
  display: flex;
  gap: 20px;
  margin-top: 4px;
  flex-wrap: wrap;
}

.radio-item {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  font-size: 14px;
  cursor: pointer;
  position: relative;
}

/* 原生 radio：透明但可聚焦/可键盘（方向键在同 name 组内切换），视觉由 .radio-dot 承担 */
.radio-native {
  position: absolute;
  left: 0;
  width: 14px;
  height: 14px;
  margin: 0;
  opacity: 0;
  cursor: pointer;
}

.radio-native:focus-visible + .radio-dot {
  outline: 2px solid var(--pine);
  outline-offset: 2px;
}

/* 自绘 radio：未选中白底灰绿描边圆环，选中松绿描边 + 内实心圆点（原生 input 仅保留键盘可达） */
.radio-dot {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  border: 2px solid #8C8A82;
  background: #fff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-sizing: border-box;
}

.radio-dot-on {
  border-color: var(--pine);
}

.radio-inner {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--pine);
}

.modal-btn-row {
  display: flex;
  gap: 12px;
  margin-top: 28px;
}

.modal-btn {
  flex: 1;
  height: 44px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 14px;
  letter-spacing: 0.2em;
  background: transparent;
  border-radius: var(--radius-control);
  cursor: pointer;
}

.modal-btn-ok {
  border: 1px solid var(--pine);
  background: var(--pine);
  color: var(--paper);
  transition: filter 100ms ease-out;
}

.modal-btn-ok:active {
  filter: brightness(0.92);
}

.modal-btn-danger {
  border: 1px solid var(--error);
  background: var(--error);
  color: var(--paper);
  transition: filter 100ms ease-out;
}

.modal-btn-danger:active {
  filter: brightness(0.92);
}

.modal-btn-cancel {
  border: 1px solid var(--ink);
  color: var(--ink);
}

.modal-btn:disabled {
  opacity: 0.6;
  cursor: default;
}

/* ---------- 问一问引擎（0.13.0）：复用 radio 基板 + chip/switch 自绘，零新增色值 ---------- */
.radio-item-off {
  opacity: 0.55;
  cursor: not-allowed;
}

.radio-text {
  display: inline-flex;
  align-items: baseline;
  gap: 8px;
}

.radio-hint {
  font-style: normal;
  font-size: 12px;
  color: var(--ink-soft);
}

.suggest-box {
  margin: 4px 0 4px 96px;
  border: 1px solid var(--line-soft);
  border-radius: var(--r-sm, 10px);
  background: var(--surface-soft);
}
.suggest-toggle {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 38px;
  padding: 0 12px;
  border: none;
  background: transparent;
  color: var(--ink-2);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  font-family: inherit;
}
.suggest-toggle:focus-visible { outline: 2px solid var(--pine); outline-offset: -2px; }
.suggest-arrow { color: var(--pine); font-weight: 500; }
.suggest-body { padding: 0 12px 10px; display: flex; flex-direction: column; gap: 8px; }
.suggest-line { display: flex; align-items: flex-start; gap: 10px; }
.suggest-k { font-size: 12px; color: var(--ink-3); line-height: 28px; flex-shrink: 0; }

.chip-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.chip {
  border: 1px solid var(--line);
  background: var(--surface);
  color: var(--ink-2);
  font-size: 12px;
  padding: 3px 10px;
  border-radius: 8px;
  cursor: pointer;
  font-family: inherit;
}

.chip:hover {
  border-color: var(--pine);
  color: var(--pine);
}

.switch-row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  cursor: pointer;
  position: relative;
}

/* 自绘开关：关闭态中性灰轨道，开启态松绿主色轨道 + 白旋钮 */
.switch-dot {
  width: 38px;
  height: 22px;
  border-radius: 11px;
  border: 1px solid #C2CEC0;
  background: #D5DDD3;
  display: inline-flex;
  align-items: center;
  padding: 0 2px;
  flex-shrink: 0;
  box-sizing: border-box;
  transition: background 100ms ease-out;
}

.switch-dot::after {
  content: "";
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.2);
  transition: transform 100ms ease-out, background 100ms ease-out;
}

.switch-dot-on {
  background: var(--pine);
  border-color: var(--pine);
}

.switch-dot-on::after {
  background: #fff;
  transform: translateX(16px);
}

.switch-text {
  font-size: 13px;
  color: var(--ink-soft);
}

.llm-keys {
  font-size: 13px;
  color: var(--ink);
}

.llm-suggest-error {
  margin-top: 8px;
  font-size: 12px;
  color: var(--error);
}

.modal-box {
  width: min(440px, calc(100vw - 32px));
  border-radius: 16px;
  border: 1px solid var(--line);
}
.modal-input {
  border: 1px solid var(--line);
  border-radius: 9px;
  height: 42px;
  padding: 0 12px;
  background: #fff;
}
.modal-btn { border-radius: 10px; }
.btn-save { background: var(--pine-grad); }

@media (max-width: 768px) {
  .settings-body { padding: 12px; }
  .settings-card { padding: 14px 12px; }
  .cat-row { flex-wrap: wrap; gap: 6px; }
  .tr { flex-wrap: wrap; gap: 8px; padding: 10px 0 10px 12px; min-height: auto; }
  .c-name { flex: 1 1 100px; }
  .c-mode { width: auto; }
  .c-op { width: auto; margin-left: auto; }
  .site-row { flex-wrap: wrap; gap: 6px 10px; padding: 8px 0; }
  .site-label { width: 100%; }
  .phone-row .site-label { line-height: 1.4; }
  .site-label.label-nowrap { width: 100%; }
  .site-input { width: 100%; flex: none; min-width: 0; }
  .chip-row, .model-help, .suggest-box { margin-left: 0; }
  .site-actions { flex-wrap: wrap; gap: 10px; }
  .llm-keys { font-size: 12px; line-height: 1.6; }
}
</style>
