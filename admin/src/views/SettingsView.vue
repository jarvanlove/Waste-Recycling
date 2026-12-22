<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { ElMessage } from "element-plus";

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
    ElMessage.error("站点信息加载失败，请确认后端已启动");
  }
}

async function onSaveSite() {
  for (const [key, limit] of Object.entries(SITE_LIMITS)) {
    const value = site.value[key as keyof typeof site.value].trim();
    if (key === "name" && !value) {
      ElMessage.warning("站点名称不能为空");
      return;
    }
    if (value.length > limit) {
      ElMessage.warning(`字段过长（上限 ${limit} 字）`);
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
    ElMessage.success("站点信息已保存，小程序即时生效");
  } catch {
    ElMessage.error("保存失败，请稍后重试");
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

const PROVIDER_OPTIONS: { value: Provider; label: string; hint: string }[] = [
  { value: "minimax", label: "MiniMax 主用", hint: "119 元 token 套餐" },
  { value: "deepseek", label: "DeepSeek 主用", hint: "纯 API 按量" },
  { value: "rule", label: "关闭 LLM（纯规则）", hint: "不花 token" },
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
  if (okCount === 0 && failed.length === 0) {
    suggestError.value = "未配置任何 API key，无法获取模型列表";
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
    ElMessage.success("引擎配置已保存，即时生效");
  } catch (err) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
    ElMessage.error(detail || "保存失败，请稍后重试");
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

/* 编辑弹窗：改名 + 计价方式（大类仅改名） */
const editing = ref<CategoryItem | null>(null);
const eName = ref("");
const eMode = ref<"weight" | "unit">("weight");
const eSaving = ref(false);

function openEdit(item: CategoryItem) {
  editing.value = item;
  eName.value = item.name;
  eMode.value = item.pricing_type;
}

function closeEdit() {
  if (!eSaving.value) editing.value = null;
}

async function confirmEdit() {
  if (!editing.value) return;
  const name = eName.value.trim();
  if (!name) {
    ElMessage.warning("品类名称不能为空");
    return;
  }
  if (name.length > 20) {
    ElMessage.warning("品类名称过长（上限 20 字）");
    return;
  }
  const payload: { name?: string; pricing_type?: "weight" | "unit" } = {};
  if (name !== editing.value.name) payload.name = name;
  const isLeaf = editing.value.parent_id !== null;
  if (isLeaf && eMode.value !== editing.value.pricing_type) payload.pricing_type = eMode.value;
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
    ElMessage.success("品类已更新");
  } catch (e) {
    ElMessage.error(errText(e));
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
const aSaving = ref(false);

function openAdd() {
  aName.value = "";
  aCat.value = parents.value.length ? parents.value[0].id : "new";
  aParentName.value = "";
  aMode.value = "weight";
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
      ElMessage.warning("请输入新大类名称");
      return;
    }
    if (parentName.length > 20) {
      ElMessage.warning("大类名称过长（上限 20 字）");
      return;
    }
  } else if (!name) {
    ElMessage.warning("请输入品类名称");
    return;
  }
  if (aCat.value !== "new" && name.length > 20) {
    ElMessage.warning("品类名称过长（上限 20 字）");
    return;
  }
  aSaving.value = true;
  try {
    if (aCat.value === "new") {
      await createCategory({ name: parentName });
    } else {
      await createCategory({ name, parent_id: aCat.value, pricing_type: aMode.value });
    }
    try {
      applyList(await fetchCategoryList());
    } catch {
      // 写入已提交：列表刷新失败不掩盖成功（重试会撞 422 同名检查）
    }
    adding.value = false;
    ElMessage.success("品类已添加");
  } catch (e) {
    ElMessage.error(errText(e));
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
    ElMessage.success("品类已删除");
  } catch (e) {
    ElMessage.error(errText(e));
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
    <div class="module-head">
      <span class="module-title">设置</span>
      <span class="module-note">站点信息与品类维护</span>
    </div>

    <!-- 品类管理（原型模块五：分组细线表 + modeTag + 添加品类） -->
    <div class="section-head">品类管理</div>
    <div v-if="catLoadError" class="state">品类加载失败，请确认后端已启动</div>
    <div v-else class="cat-table" v-loading="catLoading">
      <template v-for="(g, gi) in groups" :key="g.parent ? g.parent.id : `orphan-${gi}`">
        <div class="cat-row">
          <span>{{ g.parent ? g.parent.name : "未分组" }}</span>
          <span v-if="g.parent" class="cat-row-ops">
            <button class="mini-btn" @click="openEdit(g.parent)">编辑</button>
            <button
              class="mini-btn mini-btn-danger"
              :disabled="g.parent.has_refs"
              :title="delTip(g.parent) || '删除该大类'"
              @click="openDelete(g.parent)"
            >删除</button>
          </span>
        </div>
        <div v-for="item in g.children" :key="item.id" class="tr">
          <span class="c-name">{{ item.name }}</span>
          <span class="c-mode">
            <span class="mode-tag">{{ item.pricing_type === "unit" ? "按件" : "按重" }}</span>
          </span>
          <span class="c-op">
            <button class="op-btn" @click="openEdit(item)">编辑</button>
            <button
              class="op-btn op-btn-danger"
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

    <!-- 站点信息（原型「站长账号」按裁定改造：单例四字段表单） -->
    <div class="section-head">站点信息</div>
    <div class="site-form">
      <label class="site-row">
        <span class="site-label">站点名称</span>
        <input v-model="site.name" class="site-input" :disabled="!siteLoaded || siteSaving" placeholder="仓笑" />
      </label>
      <label class="site-row">
        <span class="site-label">营业时间</span>
        <input v-model="site.hours" class="site-input" :disabled="!siteLoaded || siteSaving" placeholder="周一至周日 8:30–19:30" />
      </label>
      <label class="site-row">
        <span class="site-label">站点地址</span>
        <input v-model="site.addr" class="site-input" :disabled="!siteLoaded || siteSaving" placeholder="青山区 建设一路 128 号" />
      </label>
      <label class="site-row">
        <span class="site-label">联系电话</span>
        <input v-model="site.phone" class="site-input" :disabled="!siteLoaded || siteSaving" placeholder="选填" />
      </label>
      <div class="site-actions">
        <button class="btn-save" :disabled="!siteLoaded || siteSaving" @click="onSaveSite">
          {{ siteSaving ? "保存中…" : "保存站点信息" }}
        </button>
        <span v-if="siteSavedAt" class="site-hint">已保存 {{ siteSavedAt }}，小程序即时生效</span>
      </div>
    </div>

    <!-- 问一问引擎（0.13.0：主用供应商选定后另一家自动为备；key 在服务器 .env） -->
    <div class="section-head">问一问引擎</div>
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
            <span class="radio-text">{{ opt.label }}<em class="radio-hint">{{ opt.hint }}</em></span>
          </label>
        </div>
      </div>
      <label class="site-row">
        <span class="site-label">主用模型</span>
        <input
          v-model="llm.llm_primary_model"
          class="site-input"
          :disabled="llm.llm_provider === 'rule' || llmSaving"
          placeholder="留空 = 主方默认最新"
        />
      </label>
      <div v-if="(suggestMap[llm.llm_provider] ?? []).length" class="chip-row">
        <button
          v-for="m in suggestMap[llm.llm_provider] ?? []"
          :key="m"
          class="chip"
          @click="llm && (llm.llm_primary_model = m)"
        >{{ m }}</button>
      </div>
      <label class="site-row">
        <span class="site-label">备用模型</span>
        <input
          v-model="llm.llm_backup_model"
          class="site-input"
          :disabled="llm.llm_provider === 'rule' || llmSaving"
          placeholder="留空 = 备方默认最新"
        />
      </label>
      <div v-if="(suggestMap[otherProvider] ?? []).length" class="chip-row">
        <button
          v-for="m in suggestMap[otherProvider] ?? []"
          :key="m"
          class="chip"
          @click="llm && (llm.llm_backup_model = m)"
        >{{ m }}</button>
      </div>
      <div class="site-row">
        <span class="site-label">自动跟随最新</span>
        <label class="switch-row">
          <input
            v-model="llm.llm_auto_refresh"
            type="checkbox"
            class="radio-native"
            :disabled="llm.llm_provider === 'rule' || llmSaving"
          />
          <span class="switch-dot" :class="{ 'switch-dot-on': llm.llm_auto_refresh }"></span>
          <span class="switch-text">每次问答前从官方接口取最新模型（token 套餐慎开）</span>
        </label>
      </div>
      <div class="site-row">
        <span class="site-label">Key 状态</span>
        <span class="llm-keys">
          MiniMax：{{ llm.minimax_configured ? "已配置" : "未配置" }} ·
          DeepSeek：{{ llm.deepseek_configured ? "已配置" : "未配置" }}
          <em class="radio-hint">（在服务器 .env 管理）</em>
        </span>
      </div>
      <div class="site-actions">
        <button class="mini-btn" :disabled="suggestLoading" @click="onRefreshModels">
          {{ suggestLoading ? "获取中…" : "刷新可选模型" }}
        </button>
        <button class="btn-save" :disabled="llmSaving" @click="onSaveLlm">
          {{ llmSaving ? "保存中…" : "保存引擎配置" }}
        </button>
        <span v-if="llmSavedAt" class="site-hint">已保存 {{ llmSavedAt }}，即时生效</span>
      </div>
      <div v-if="suggestError" class="llm-suggest-error">{{ suggestError }}</div>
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
              <input v-model="eMode" type="radio" class="radio-native" name="edit-mode" value="weight" :disabled="eSaving" />
              <span class="radio-dot" :class="{ 'radio-dot-on': eMode === 'weight' }">
                <span v-if="eMode === 'weight'" class="radio-inner"></span>
              </span>
              <span>按重（kg）</span>
            </label>
            <label class="radio-item">
              <input v-model="eMode" type="radio" class="radio-native" name="edit-mode" value="unit" :disabled="eSaving" />
              <span class="radio-dot" :class="{ 'radio-dot-on': eMode === 'unit' }">
                <span v-if="eMode === 'unit'" class="radio-inner"></span>
              </span>
              <span>按件（台）</span>
            </label>
          </div>
          <div class="modal-note">修改计价方式会同步更新今日价目的计量单位，历史记录不变</div>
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
              <input v-model="aMode" type="radio" class="radio-native" name="add-mode" value="unit" :disabled="aSaving" />
              <span class="radio-dot" :class="{ 'radio-dot-on': aMode === 'unit' }">
                <span v-if="aMode === 'unit'" class="radio-inner"></span>
              </span>
              <span>按件（台）</span>
            </label>
          </div>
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
/* 与原型 dir-1-admin 模块五一致：模块头单墨线 / sectionHead / 分组细线表 / modeTag / 墨线按钮 */
.settings-page {
  background: var(--paper);
  min-height: 100%;
  padding: 28px 32px 36px;
  color: var(--ink);
}

.module-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--ink);
}

.module-title {
  font-size: 18px;
  font-weight: 400;
  letter-spacing: 0.1em;
}

.module-note {
  font-size: 14px;
  color: var(--ink-soft);
  letter-spacing: 0.05em;
}

.section-head {
  font-size: 12px;
  color: var(--ink-soft);
  letter-spacing: 0.25em;
  margin-top: 30px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--ink);
}

.state {
  margin-top: 20px;
  font-size: 14px;
  color: var(--ink-soft);
}

.cat-table {
  margin-top: 4px;
}

.cat-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  color: var(--ink-soft);
  letter-spacing: 0.25em;
  padding: 18px 0 6px;
}

.cat-row-ops {
  display: flex;
  gap: 8px;
  letter-spacing: 0.1em;
}

.tr {
  display: flex;
  align-items: center;
  min-height: 56px;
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
  width: 110px;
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
  width: 170px;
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
  min-height: 56px;
  border-bottom: 1px solid var(--hairline-soft);
  font-size: 14px;
  cursor: default;
}

.site-label {
  width: 72px;
  flex-shrink: 0;
  color: var(--ink-soft);
}

.site-input {
  flex: 1;
  border: none;
  border-bottom: 1px solid transparent;
  background: transparent;
  font-size: 14px;
  padding: 6px 0;
  color: var(--ink);
  border-radius: var(--radius-control);
  outline: none;
  font-family: var(--sans);
}

.site-input:focus {
  border-bottom-color: var(--ink);
}

.site-input:disabled {
  color: var(--ink-soft);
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

.radio-dot {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  border: 1px solid var(--ink);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.radio-dot-on {
  border: 1px solid var(--pine);
}

.radio-inner {
  width: 6px;
  height: 6px;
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

.chip-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 4px 0 8px 96px;
}

.chip {
  border: 1px solid var(--ink);
  background: transparent;
  color: var(--ink);
  font-size: 12px;
  padding: 3px 10px;
  border-radius: 3px;
  cursor: pointer;
  transition: filter 100ms ease-out;
}

.chip:hover {
  background: var(--hairline-soft);
}

.switch-row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  cursor: pointer;
  position: relative;
}

.switch-dot {
  width: 32px;
  height: 18px;
  border-radius: 9px;
  border: 1px solid var(--ink);
  display: inline-flex;
  align-items: center;
  padding: 0 2px;
  flex-shrink: 0;
  transition: background 100ms ease-out;
}

.switch-dot::after {
  content: "";
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: var(--ink);
  transition: transform 100ms ease-out;
}

.switch-dot-on {
  background: var(--pine);
  border-color: var(--pine);
}

.switch-dot-on::after {
  background: var(--paper);
  transform: translateX(14px);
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
</style>
