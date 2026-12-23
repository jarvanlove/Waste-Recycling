<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from "vue";
import { fetchInventory, type FlowDirection, type Inventory, type InventoryItem } from "../api/inventory";
import { fetchCategoryList } from "../api/categories";
import { fetchMixedBatches, sortMixedBatch, type MixedBatch } from "../api/mixed";
import UiIcon from "../components/UiIcon.vue";
import { calcSortPreview, type SortRowInput } from "../utils/credit-calc";

const data = ref<Inventory | null>(null);
const errorMsg = ref("");
const loading = ref(false);

const now = new Date();
const dateNote = `${now.getMonth() + 1}月${now.getDate()}日`;

// 0.18.0：出入库流水品类/方向筛选 + 分页（品类结余汇总不受筛选影响）
const flowCatId = ref<number | null>(null);
const flowDir = ref<FlowDirection | null>(null);
const flowPage = ref(1);
const flowPageSize = 20;
const flowCatOpen = ref(false);
const flowCatIndex = ref(0);
const flowCatBtn = ref<HTMLButtonElement | null>(null);
const flowCatMenu = ref<HTMLDivElement | null>(null);

// 品类选项直接取未筛选的库存结余表（已按大类/品类排序，含全部有入库活动的叶子品类），
// 不再额外调用带四路引用计数的设置品类接口（0.18.0 审查修复）
const flowCatOptions = computed(() => [
  { id: null as number | null, name: "全部品类" },
  ...(data.value?.items ?? []).map((i) => ({ id: i.category_id as number | null, name: i.name })),
]);
const flowCatName = computed(
  () => flowCatOptions.value.find((o) => o.id === flowCatId.value)?.name ?? "全部品类",
);
const totalFlowPages = computed(() =>
  Math.max(1, Math.ceil((data.value?.recent_total ?? 0) / flowPageSize)),
);

let reloadSeq = 0; // 只允许最新一轮 GET 更新页面（防旧响应盖新）
async function reload() {
  const my = ++reloadSeq;
  loading.value = true;
  try {
    const resp = await fetchInventory({
      category_id: flowCatId.value ?? undefined,
      direction: flowDir.value ?? undefined,
      page: flowPage.value,
      page_size: flowPageSize,
    });
    if (my === reloadSeq) {
      data.value = resp;
      errorMsg.value = "";
    }
  } catch {
    if (my === reloadSeq) errorMsg.value = "库存加载失败，请重试";
  } finally {
    if (my === reloadSeq) loading.value = false;
  }
}
function onRetry() {
  void reload();
}
const batches = ref<MixedBatch[]>([]);
const batchFilter = ref<"all" | "open" | "closed">("all");
const batchOpenCount = ref(0);
const batchLoading = ref(false);
const batchMsg = ref("");
const expandedBatches = ref<Record<number, boolean>>({});
const categoryOpts = ref<{ id: number; name: string }[]>([]);

const sortBatch = ref<MixedBatch | null>(null);
const sortRows = ref<SortRowInput[]>([{ categoryId: null, weight: "" }]);
const closeRemaining = ref(false);
const sortSubmitting = ref(false);
const sortError = ref("");
const sortOpenIdx = ref(-1);
let sortIdemKey = "";

const sortPreview = computed(() =>
  sortBatch.value
    ? calcSortPreview(sortBatch.value.remaining_weight, sortRows.value, closeRemaining.value)
    : { valid: false, error: "", sumText: "0.00", afterText: "0.00", lossText: "0.00" },
);

function canCloseRemaining(): boolean {
  if (!sortBatch.value) return false;
  const remC = Math.round(Number(sortBatch.value.remaining_weight) * 100);
  const sumC = Math.round(Number(sortPreview.value.sumText) * 100);
  const left = remC - sumC;
  return left > 0 && left <= 50;
}

const sortBtnEls = new Map<number, HTMLButtonElement>();
const sortMenuEls = new Map<number, HTMLDivElement>();

function newSortKey(): string {
  return typeof crypto !== "undefined" && crypto.randomUUID
    ? crypto.randomUUID()
    : `sort-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

async function loadCategoriesOnce() {
  if (categoryOpts.value.length > 0) return;
  try {
    const resp = await fetchCategoryList();
    categoryOpts.value = (resp.items || [])
      .filter((c) => c.parent_id !== null && c.pricing_type === "weight" && c.name !== "混装暂存")
      .map((c) => ({ id: c.id, name: c.name }));
  } catch {
    categoryOpts.value = [];
  }
}

async function reloadBatches() {
  batchLoading.value = true;
  try {
    const resp = await fetchMixedBatches(batchFilter.value);
    batches.value = resp.items;
    batchOpenCount.value = resp.open_count;
  } catch {
    // 批次接口异常不阻塞主库存结余展示
    batches.value = [];
  } finally {
    batchLoading.value = false;
  }
}

function setBatchFilter(f: "all" | "open" | "closed") {
  if (batchFilter.value === f) return;
  batchFilter.value = f;
  void reloadBatches();
}

function batchPct(b: MixedBatch): string {
  const total = Number(b.total_weight) || 0;
  if (total <= 0) return "0%";
  const sorted = Number(b.sorted_weight) || 0;
  return `${Math.min(100, Math.max(0, (sorted / total) * 100)).toFixed(1)}%`;
}

function fmtBatchTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 16);
  return `${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")} ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

function openSort(b: MixedBatch) {
  sortBatch.value = b;
  sortRows.value = [{ categoryId: null, weight: "" }];
  closeRemaining.value = false;
  sortError.value = "";
  sortOpenIdx.value = -1;
  sortIdemKey = newSortKey();
  void loadCategoriesOnce();
}

function closeSort() {
  if (sortSubmitting.value) return;
  sortBatch.value = null;
  sortOpenIdx.value = -1;
}

function onSortDrawerKeydown(e: KeyboardEvent) {
  if (e.key === "Escape") {
    e.stopPropagation();
    if (sortOpenIdx.value !== -1) closeSortMenu(sortOpenIdx.value);
    else closeSort();
  }
}

function addSortRow() {
  sortRows.value.push({ categoryId: null, weight: "" });
}

function removeSortRow(idx: number) {
  sortRows.value.splice(idx, 1);
  if (sortRows.value.length === 0) sortRows.value.push({ categoryId: null, weight: "" });
}

function catName(id: number | null): string {
  if (id === null) return "选择品类";
  return categoryOpts.value.find((c) => c.id === id)?.name || `品类 #${id}`;
}

function setSortBtnRef(idx: number, el: unknown) {
  if (el instanceof HTMLButtonElement) sortBtnEls.set(idx, el);
  else sortBtnEls.delete(idx);
}
function setSortMenuRef(idx: number, el: unknown) {
  if (el instanceof HTMLDivElement) sortMenuEls.set(idx, el);
  else sortMenuEls.delete(idx);
}

async function openSortMenu(idx: number) {
  sortOpenIdx.value = idx;
  await nextTick();
  const opts = sortMenuEls.get(idx)?.querySelectorAll("button");
  const sel = categoryOpts.value.findIndex((c) => c.id === sortRows.value[idx]?.categoryId);
  opts?.[Math.max(0, sel)]?.focus();
}
function closeSortMenu(idx: number, refocus = true) {
  sortOpenIdx.value = -1;
  if (refocus) sortBtnEls.get(idx)?.focus();
}
function chooseSortCat(idx: number, id: number) {
  if (!sortRows.value[idx]) return;
  sortRows.value[idx].categoryId = id;
  closeSortMenu(idx);
}
function onSortBtnKeydown(e: KeyboardEvent, idx: number) {
  if (e.key === "Enter" || e.key === " " || e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    void openSortMenu(idx);
  }
}
function onSortOptKeydown(e: KeyboardEvent, idx: number) {
  const len = categoryOpts.value.length;
  if (len === 0) return;
  const els = Array.from(sortMenuEls.get(idx)?.querySelectorAll("button") ?? []);
  const cur = Math.max(0, els.indexOf(e.target as HTMLButtonElement));
  if (e.key === "ArrowDown") {
    e.preventDefault();
    (els[(cur + 1) % len] as HTMLButtonElement | undefined)?.focus();
  } else if (e.key === "ArrowUp") {
    e.preventDefault();
    (els[(cur - 1 + len) % len] as HTMLButtonElement | undefined)?.focus();
  } else if (e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    const opt = categoryOpts.value[cur];
    if (opt) chooseSortCat(idx, opt.id);
  } else if (e.key === "Escape") {
    e.preventDefault();
    e.stopPropagation();
    closeSortMenu(idx);
  }
}
function onSortFocusout(e: FocusEvent, idx: number) {
  if (sortOpenIdx.value !== idx) return;
  const next = e.relatedTarget as HTMLElement | null;
  if (next && (sortBtnEls.get(idx) === next || sortMenuEls.get(idx)?.contains(next))) return;
  sortOpenIdx.value = -1;
}

async function submitSort() {
  if (!sortBatch.value || sortSubmitting.value) return;
  if (!sortPreview.value.valid) {
    sortError.value = sortPreview.value.error || "拆包明细有误";
    return;
  }
  sortError.value = "";
  sortSubmitting.value = true;
  const merged = new Map<number, number>();
  for (const r of sortRows.value) {
    if (r.categoryId === null || r.weight.trim() === "") continue;
    const c = Math.round(Number(r.weight) * 100);
    merged.set(r.categoryId, (merged.get(r.categoryId) || 0) + c);
  }
  try {
    const updated = await sortMixedBatch(sortBatch.value.id, {
      items: Array.from(merged.entries()).map(([category_id, c]) => ({
        category_id,
        weight: (c / 100).toFixed(2),
      })),
      close_remaining: closeRemaining.value || undefined,
      idempotency_key: sortIdemKey,
    });
    sortBatch.value = null;
    sortOpenIdx.value = -1;
    batchMsg.value = updated.status === "closed"
      ? `批次 ${updated.batch_no} 已完成拆包分拣并结批`
      : `拆包已入库：剩余可拆 ${updated.remaining_weight} kg`;
    await Promise.all([reload(), reloadBatches()]);
  } catch (e: unknown) {
    const detail = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
    sortError.value = typeof detail === "string" ? detail : "拆包提交失败，请原样重试（不会重复扣减）";
  } finally {
    sortSubmitting.value = false;
  }
}

onMounted(() => {
  onRetry();
  void reloadBatches();
});

onUnmounted(() => {
  sortBatch.value = null;
});

function setFlowDir(d: FlowDirection | null) {
  flowDir.value = d;
  flowPage.value = 1;
  onRetry();
}

function goFlowPage(delta: number) {
  if (loading.value) return;
  const next = Math.min(totalFlowPages.value, Math.max(1, flowPage.value + delta));
  if (next === flowPage.value) return;
  flowPage.value = next;
  onRetry();
}

function flowCatEls(): HTMLButtonElement[] {
  return Array.from(flowCatMenu.value?.querySelectorAll("button") ?? []);
}

function chooseFlowCat(id: number | null) {
  flowCatId.value = id;
  flowPage.value = 1;
  flowCatOpen.value = false;
  flowCatBtn.value?.focus();
  onRetry();
}

async function openFlowCatMenu() {
  const i = flowCatOptions.value.findIndex((o) => o.id === flowCatId.value);
  flowCatIndex.value = i >= 0 ? i : 0;
  flowCatOpen.value = true;
  await nextTick();
  flowCatEls()[flowCatIndex.value]?.focus();
}

function closeFlowCatMenu() {
  flowCatOpen.value = false;
  flowCatBtn.value?.focus();
}

function onFlowCatBtnKeydown(e: KeyboardEvent) {
  if (e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    if (flowCatOpen.value) closeFlowCatMenu();
    else void openFlowCatMenu();
  } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    void openFlowCatMenu();
  } else if (e.key === "Escape" && flowCatOpen.value) {
    closeFlowCatMenu();
  }
}

function onFlowCatOptionKeydown(e: KeyboardEvent) {
  const len = flowCatOptions.value.length;
  if (e.key === "ArrowDown") {
    e.preventDefault();
    const els = flowCatEls();
    const cur = els.indexOf(e.target as HTMLButtonElement);
    flowCatIndex.value = ((cur >= 0 ? cur : flowCatIndex.value) + 1) % len;
    els[flowCatIndex.value]?.focus();
  } else if (e.key === "ArrowUp") {
    e.preventDefault();
    const els = flowCatEls();
    const cur = els.indexOf(e.target as HTMLButtonElement);
    flowCatIndex.value = ((cur >= 0 ? cur : flowCatIndex.value) - 1 + len) % len;
    els[flowCatIndex.value]?.focus();
  } else if (e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    const idx = flowCatEls().indexOf(e.target as HTMLButtonElement);
    chooseFlowCat(flowCatOptions.value[idx >= 0 ? idx : flowCatIndex.value].id);
  } else if (e.key === "Escape") {
    e.preventDefault();
    closeFlowCatMenu();
  }
}

function onFlowCatFocusout(e: FocusEvent) {
  const next = e.relatedTarget as HTMLElement | null;
  if (next && (next === flowCatBtn.value || flowCatMenu.value?.contains(next))) return;
  flowCatOpen.value = false;
}

function fmtTime(iso: string): string {
  const d = new Date(iso);
  const hm = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  const startOf = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const dayDiff = Math.round((startOf(new Date()) - startOf(d)) / 86400000);
  if (dayDiff === 0) return `今天 ${hm}`;
  if (dayDiff === 1) return `昨天 ${hm}`;
  return `${d.getMonth() + 1}月${d.getDate()}日 ${hm}`;
}

// 结余显示按流水数据而非品类当前计价方式：
// seed 可原地改 pricing_type，品类改型后历史入库的计量不应被隐藏（改型前 kg + 改型后台 并列显示）
function stockText(item: InventoryItem): string {
  const parts: string[] = [];
  if (Number(item.total_weight) > 0) parts.push(`${item.total_weight} kg`);
  if (Number(item.total_quantity) > 0) parts.push(`${item.total_quantity} 台`);
  return parts.join(" · ");
}

// 按大类分组（服务端已按 parent_name、name 排序）
const groups = computed(() => {
  const result: { parent: string; items: InventoryItem[] }[] = [];
  for (const item of data.value?.items ?? []) {
    const last = result[result.length - 1];
    if (last && last.parent === item.parent_name) {
      last.items.push(item);
    } else {
      result.push({ parent: item.parent_name, items: [item] });
    }
  }
  return result;
});
</script>

<template>
  <div class="inventory-page">
    <div class="module-head">
      <span class="module-title">库存</span>
      <span class="module-note">{{ dateNote }}</span>
    </div>

    <div v-if="errorMsg" class="error-line">
      {{ errorMsg }}
      <button class="retry-btn" :disabled="loading" @click="onRetry">
        {{ loading ? "加载中…" : "重试" }}
      </button>
    </div>

    <template v-if="data">
      <!-- 汇总三格：数量而非金额 -->
      <div class="sum-row">
        <div class="sum-cell sum-cell-first">
          <div class="sum-label">在库品类</div>
          <div class="sum-num">{{ data.total_categories }}</div>
        </div>
        <div class="sum-cell">
          <div class="sum-label">在库总重</div>
          <div class="sum-num">{{ data.total_weight }} kg</div>
        </div>
        <div class="sum-cell">
          <div class="sum-label">在库总件</div>
          <div class="sum-num sum-num-green">{{ data.total_quantity }} 台</div>
        </div>
      </div>

      <!-- 混装暂存批次（0.25.0） -->
      <div class="mb-section">
        <div class="mb-head">
          <div>
            <div class="section-title">混装暂存批次</div>
            <div class="mb-sub">进行中 {{ batchOpenCount }} 批 · 拆包后「混装暂存」扣减、对应品类入库，总重守恒</div>
          </div>
          <div class="mb-filters" role="group" aria-label="批次状态筛选">
            <button
              v-for="f in ([['all', '全部'], ['open', '分拣中'], ['closed', '已完结']] as const)"
              :key="f[0]"
              type="button"
              class="mb-filter-btn"
              :class="{ on: batchFilter === f[0] }"
              @click="setBatchFilter(f[0])"
            >{{ f[1] }}</button>
          </div>
        </div>
        <div v-if="batchMsg" class="u-banner-ok mb-banner" role="status">{{ batchMsg }}</div>
        <div v-if="batchLoading && batches.length === 0" class="tr-empty">批次加载中…</div>
        <div v-else-if="batches.length === 0" class="tr-empty">暂无混装批次 — 可在称重结算台切换「混装一口价」开单</div>
        <div v-else class="mb-list">
          <div v-for="b in batches" :key="b.id" class="mb-card">
            <div class="mb-card-main">
              <div class="mb-card-top">
                <span class="mb-no">{{ b.batch_no }}</span>
                <span class="u-badge" :class="b.status === 'open' ? 'u-badge-pine' : 'u-badge-gray'">{{ b.status === "open" ? "分拣中" : "已完结" }}</span>
                <span v-if="b.method === 'credit'" class="u-badge u-badge-ochre">赊账</span>
                <span class="mb-price">一口价 ¥{{ b.amount }}</span>
              </div>
              <div class="mb-progress" role="progressbar" :aria-valuenow="Number(b.sorted_weight)" aria-valuemin="0" :aria-valuemax="Number(b.total_weight)">
                <div class="mb-progress-fill" :style="{ width: batchPct(b) }"></div>
              </div>
              <div class="mb-meta">
                <span>已拆 {{ b.sorted_weight }} / 总重 {{ b.total_weight }} kg · 剩余 <strong>{{ b.remaining_weight }} kg</strong></span>
                <span class="mb-time">{{ fmtBatchTime(b.created_at) }} · {{ b.contact_name || "散客" }}</span>
              </div>
              <div v-if="Number(b.loss_weight) > 0" class="mb-loss">含分拣尾差损耗 {{ b.loss_weight }} kg</div>
              <div v-if="expandedBatches[b.id] && b.items.length > 0" class="mb-items">
                <div v-for="(it, i) in b.items" :key="i" class="mb-item-row">{{ it.category_name }}：拆出 {{ it.weight }} kg</div>
              </div>
            </div>
            <div class="mb-actions">
              <button type="button" class="mb-detail-btn" @click="expandedBatches[b.id] = !expandedBatches[b.id]">
                {{ expandedBatches[b.id] ? "收起明细" : `拆包记录(${b.items.length})` }}
              </button>
              <button type="button" class="d-btn d-btn-p mb-sort-btn" :disabled="b.status !== 'open'" @click="openSort(b)">拆包分拣</button>
            </div>
          </div>
        </div>
      </div>

      <!-- 按大类分组的品类结余表 -->
      <div class="tr-head">
        <span class="c-name">品类</span>
        <span class="c-stock c-stock-head">结余</span>
        <span class="c-last">最近入库</span>
      </div>
      <template v-if="groups.length > 0">
        <template v-for="g in groups" :key="g.parent">
          <div class="tr-group">{{ g.parent }}</div>
          <div v-for="item in g.items" :key="item.category_id" class="tr">
            <span class="c-name">{{ item.name }}</span>
            <span class="c-stock">{{ stockText(item) }}</span>
            <span class="c-last">{{ fmtTime(item.last_in_at) }}</span>
          </div>
        </template>
      </template>
      <div v-else class="tr-empty">暂无入库记录，结算成功后自动入库</div>

      <!-- 出入库流水（入库 + 出库，0.11.0 起双向；0.18.0 起筛选分页） -->
      <div class="section-head">出入库流水</div>
      <div class="flow-filter">
        <div class="flow-cat-wrap" @focusout="onFlowCatFocusout">
          <button
            ref="flowCatBtn"
            type="button"
            class="flow-cat-btn"
            :aria-expanded="flowCatOpen"
            @click="flowCatOpen ? (flowCatOpen = false) : openFlowCatMenu()"
            @keydown="onFlowCatBtnKeydown"
          >
            <span>{{ flowCatName }}</span>
            <svg width="10" height="6" viewBox="0 0 10 6" aria-hidden="true">
              <path d="M1 1 L5 5 L9 1" fill="none" stroke="currentColor" stroke-width="1.2" />
            </svg>
          </button>
          <div v-if="flowCatOpen" ref="flowCatMenu" class="flow-cat-menu" role="listbox" @keydown="onFlowCatOptionKeydown">
            <button
              v-for="(opt, i) in flowCatOptions"
              :key="opt.id ?? -1"
              type="button"
              role="option"
              :aria-selected="flowCatId === opt.id"
              :class="['flow-cat-opt', { 'flow-cat-opt-on': flowCatId === opt.id, 'flow-cat-opt-active': flowCatIndex === i }]"
              @click="chooseFlowCat(opt.id)"
            >
              {{ opt.name }}
            </button>
          </div>
        </div>
        <div class="seg-group" role="group" aria-label="流水方向">
          <button
            v-for="d in ([[null, '全部'], ['in', '入库'], ['out', '出库']] as const)"
            :key="d[0] ?? 'all'"
            type="button"
            class="seg-btn"
            :class="{ 'seg-btn-on': flowDir === d[0] }"
            @click="setFlowDir(d[0])"
          >{{ d[1] }}</button>
        </div>
      </div>
      <div v-if="data.recent.length === 0" class="tr-empty">暂无符合条件的流水</div>
      <div v-for="flow in data.recent" :key="flow.id" class="tr tr-recent">
        <span class="c-name c-note">
          <span class="flow-dir" :class="{ 'flow-dir-out': flow.direction === 'out' }">
            {{ flow.direction === "out" ? "出库" : "入库" }}
          </span>
          {{ flow.category_name }} · {{ flow.note }}
          <span v-if="flow.sale_id != null" class="flow-sale">单 #{{ flow.sale_id }}</span>
        </span>

        <span class="c-last c-recent-meta">
          {{ flow.weight != null ? `${flow.weight} kg` : `${flow.quantity} 台` }} · {{ fmtTime(flow.created_at) }}
        </span>
      </div>
      <div v-if="data.recent_total > 0" class="pager">
        <span class="pager-total">共 {{ data.recent_total }} 条</span>
        <button type="button" class="pager-btn" :disabled="flowPage <= 1 || loading" @click="goFlowPage(-1)">上一页</button>
        <span class="pager-info">第 {{ flowPage }} / {{ totalFlowPages }} 页</span>
        <button type="button" class="pager-btn" :disabled="flowPage >= totalFlowPages || loading" @click="goFlowPage(1)">下一页</button>
      </div>
    </template>

    <!-- 拆包分拣右侧抽屉 -->
    <div v-if="sortBatch" class="sort-overlay" @click.self="closeSort">
      <aside class="sort-drawer" role="dialog" aria-modal="true" aria-label="拆包分拣" @keydown="onSortDrawerKeydown">
        <div class="sort-head">
          <div>
            <div class="sort-title">拆包分拣</div>
            <div class="sort-sub">{{ sortBatch.batch_no }} · 一口价 ¥{{ sortBatch.amount }}</div>
          </div>
          <button type="button" class="sort-close" aria-label="关闭拆包抽屉" @click="closeSort">
            <UiIcon name="x" :size="18" />
          </button>
        </div>

        <div class="sort-stats">
          <div><span>收购总重</span><b>{{ sortBatch.total_weight }} kg</b></div>
          <div><span>已拆重量</span><b>{{ sortBatch.sorted_weight }} kg</b></div>
          <div><span>剩余可拆</span><b class="pine">{{ sortBatch.remaining_weight }} kg</b></div>
        </div>

        <div class="sort-label">本次拆入品类与重量</div>
        <div v-if="categoryOpts.length === 0" class="sort-cat-empty">正在加载可选品类…</div>
        <div v-for="(row, idx) in sortRows" :key="idx" class="sort-row">
          <div class="sort-row-top">
            <div class="sort-cat-wrap" @focusout="onSortFocusout($event, idx)">
              <button
                :ref="(el) => setSortBtnRef(idx, el)"
                type="button"
                class="sort-cat-btn"
                aria-haspopup="listbox"
                :aria-expanded="sortOpenIdx === idx"
                @click="sortOpenIdx === idx ? closeSortMenu(idx, false) : openSortMenu(idx)"
                @keydown="onSortBtnKeydown($event, idx)"
              >
                <span>{{ catName(row.categoryId) }}</span>
                <span class="caret">▾</span>
              </button>
              <div
                v-if="sortOpenIdx === idx"
                :ref="(el) => setSortMenuRef(idx, el)"
                class="sort-cat-menu"
                role="listbox"
                aria-label="选择拆入品类"
              >
                <button
                  v-for="opt in categoryOpts"
                  :key="opt.id"
                  type="button"
                  role="option"
                  class="sort-cat-opt"
                  :aria-selected="row.categoryId === opt.id"
                  @click="chooseSortCat(idx, opt.id)"
                  @keydown="onSortOptKeydown($event, idx)"
                >{{ opt.name }}</button>
                <div v-if="categoryOpts.length === 0" class="sort-cat-empty">暂无按重叶子品类</div>
              </div>
            </div>
            <div class="sort-w-box">
              <input v-model="row.weight" type="text" inputmode="decimal" placeholder="0.00" :aria-label="`第${idx + 1}行拆出重量`" />
              <span>kg</span>
            </div>
            <button type="button" class="sort-del" :aria-label="`删除第${idx + 1}行`" @click="removeSortRow(idx)">×</button>
          </div>
          <div class="sort-row-note">将从「混装暂存」扣减，计入「{{ catName(row.categoryId) }}」库存</div>
        </div>

        <button type="button" class="sort-add-btn" @click="addSortRow">+ 再添加一行品类</button>

        <div v-if="canCloseRemaining() || closeRemaining" class="sort-loss-box">
          <button
            type="button"
            class="sort-check"
            role="checkbox"
            :aria-checked="closeRemaining"
            @click="closeRemaining = !closeRemaining"
          >
            <span class="sort-check-box" :class="{ on: closeRemaining }">{{ closeRemaining ? "✓" : "" }}</span>
            <span>尾差 {{ sortPreview.lossText !== "0.00" ? sortPreview.lossText : ((Math.round(Number(sortBatch.remaining_weight) * 100) - Math.round(Number(sortPreview.sumText) * 100)) / 100).toFixed(2) }} kg 按分拣损耗完结批次</span>
          </button>
        </div>

        <div class="sort-summary" :class="{ invalid: !sortPreview.valid && sortRows.some(r => r.weight.trim()) }">
          <div>本次再拆出 <strong>{{ sortPreview.sumText }} kg</strong></div>
          <div>拆完后批次剩余 <strong>{{ sortPreview.afterText }} kg</strong></div>
          <div v-if="Number(sortPreview.lossText) > 0 && closeRemaining" class="sort-loss-note">损耗 {{ sortPreview.lossText }} kg 计入暂存出库，批次结清</div>
        </div>
        <div v-if="sortError || (!sortPreview.valid && sortRows.some(r => r.weight.trim()) && (sortPreview.error.includes('超过') || sortPreview.error.includes('尾差')))" class="sort-err" role="alert">
          {{ sortError || sortPreview.error }}
        </div>

        <div class="sort-history" v-if="sortBatch.items.length > 0">
          <div class="sort-label">历史拆包记录</div>
          <div v-for="(it, i) in sortBatch.items" :key="i" class="sort-hist-row">{{ it.category_name }} · {{ it.weight }} kg</div>
        </div>

        <div class="sort-foot">
          <button type="button" class="d-btn d-btn-o" :disabled="sortSubmitting" @click="closeSort">取消</button>
          <button type="button" class="d-btn d-btn-p sort-confirm" :disabled="!sortPreview.valid || sortSubmitting" @click="submitSort">
            {{ sortSubmitting ? "入库中…" : "确认拆包入库" }}
          </button>
        </div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
/* 无高保真原型基线（有意差异，见 UI_CONTRACT Project Facts）：
   版式块沿用 LedgerView 既有节奏，颜色一律走 tokens.css 变量 */
.inventory-page {
  background: var(--paper);
  min-height: 100%;
  padding: 28px 32px 32px;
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
  letter-spacing: 0.1em;
}

.module-note {
  font-size: 14px;
  color: var(--ink-soft);
  letter-spacing: 0.05em;
}

.error-line {
  margin-top: 14px;
  font-size: 14px;
  color: var(--error);
  display: flex;
  align-items: center;
  gap: 12px;
}

.retry-btn {
  height: 32px;
  padding: 0 14px;
  border: 1px solid var(--ink);
  color: var(--ink);
  font-size: 12px;
  letter-spacing: 0.1em;
  background: transparent;
  border-radius: var(--radius-control);
  cursor: pointer;
  font-family: inherit;
}

.sum-row {
  display: flex;
  margin-top: 24px;
  border-top: 1px solid var(--ink);
  border-bottom: 1px solid var(--hairline);
}

.sum-cell {
  flex: 1;
  padding: 18px 24px 20px;
  border-left: 1px solid var(--hairline);
}

.sum-cell-first {
  border-left: none;
}

.sum-label {
  font-size: 12px;
  color: var(--ink-soft);
  letter-spacing: 0.2em;
}

.sum-num {
  font-family: var(--serif);
  font-size: 34px;
  font-weight: 600;
  margin-top: 8px;
  font-variant-numeric: tabular-nums;
}

.sum-num-green {
  color: var(--pine);
}

.tr-head {
  display: flex;
  align-items: baseline;
  padding: 0 0 10px;
  margin-top: 30px;
  border-bottom: 1px solid var(--ink);
  font-size: 12px;
  color: var(--ink-soft);
  letter-spacing: 0.15em;
}

.tr {
  display: flex;
  align-items: center;
  min-height: 48px;
  border-bottom: 1px solid var(--hairline-soft);
  font-size: 14px;
}

.tr-group {
  padding: 14px 0 8px;
  font-size: 12px;
  color: var(--ink-soft);
  letter-spacing: 0.25em;
  border-bottom: 1px solid var(--hairline-soft);
}

.tr-empty {
  padding: 22px 0;
  font-size: 14px;
  color: var(--ink-soft);
  border-bottom: 1px solid var(--hairline-soft);
}

.c-name {
  flex: 1;
  min-width: 0;
}

.c-stock {
  width: 130px;
  flex-shrink: 0;
  text-align: right;
  font-family: var(--serif);
  font-weight: 600;
  font-size: 15px;
  font-variant-numeric: tabular-nums;
}

.c-stock-head {
  font-family: inherit;
  font-weight: 400;
  font-size: 12px;
}

.c-last {
  width: 150px;
  flex-shrink: 0;
  text-align: right;
  color: var(--ink-soft);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.section-head {
  font-size: 12px;
  color: var(--ink-soft);
  letter-spacing: 0.25em;
  margin-top: 36px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--ink);
}

.flow-sale {
  margin-left: 6px;
  font-size: 12px;
  opacity: 0.6;
}
.tr-recent {
  min-height: 40px;
}

.c-note {
  font-size: 13px;
}

.flow-dir {
  display: inline-block;
  margin-right: 8px;
  font-size: 12px;
  letter-spacing: 0.15em;
  color: var(--ink-soft);
  border: 1px solid var(--hairline);
  padding: 1px 6px;
  border-radius: var(--radius-control);
}

.flow-dir-out {
  color: var(--error);
  border-color: var(--error);
}

.c-recent-meta {
  font-size: 12px;
}

.flow-filter {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 12px;
}

.flow-cat-wrap {
  position: relative;
  min-width: 180px;
}

.flow-cat-btn {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-control);
  background: transparent;
  font-size: 13px;
  color: var(--ink);
  padding: 7px 10px;
  cursor: pointer;
  font-family: inherit;
  text-align: left;
}

.flow-cat-menu {
  position: absolute;
  top: calc(100% + 4px);
  left: 0;
  min-width: 100%;
  z-index: 5;
  background: var(--paper);
  border: 1px solid var(--ink);
  max-height: 220px;
  overflow-y: auto;
}

.flow-cat-opt {
  display: block;
  width: 100%;
  border: none;
  border-bottom: 1px solid var(--hairline-soft);
  background: transparent;
  font-size: 13px;
  color: var(--ink);
  padding: 9px 12px;
  cursor: pointer;
  font-family: inherit;
  text-align: left;
}

.flow-cat-opt:last-child {
  border-bottom: none;
}

.flow-cat-opt-active {
  background: rgba(47, 93, 58, 0.08);
}

.flow-cat-opt-on {
  color: var(--pine);
}

.seg-group {
  display: inline-flex;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-control);
  overflow: hidden;
}

.seg-btn {
  border: none;
  border-right: 1px solid var(--hairline);
  background: transparent;
  color: var(--ink-soft);
  font-size: 13px;
  padding: 7px 12px;
  cursor: pointer;
  font-family: inherit;
}

.seg-btn:last-child {
  border-right: none;
}

.seg-btn-on {
  background: var(--pine);
  color: var(--paper);
}

.flow-cat-btn:focus-visible,
.flow-cat-opt:focus-visible,
.seg-btn:focus-visible,
.pager-btn:focus-visible {
  outline: 2px solid var(--pine);
  outline-offset: 2px;
}

.pager {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 12px;
  padding-top: 12px;
  font-size: 13px;
  color: var(--ink-soft);
}

.pager-total {
  margin-right: auto;
  font-variant-numeric: tabular-nums;
}

.pager-btn {
  border: 1px solid var(--hairline);
  background: transparent;
  color: var(--ink);
  font-size: 13px;
  padding: 6px 12px;
  border-radius: var(--radius-control);
  cursor: pointer;
  font-family: inherit;
}

.pager-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

@media (max-width: 768px) {
  .inventory-page { padding-left: 16px; padding-right: 16px; }
  .sum-cell { padding: 14px 12px 16px; min-width: 0; }
  .sum-label { white-space: nowrap; letter-spacing: 0.06em; }
  .sum-num { font-size: 22px; }
}

.mb-section { margin-top: 28px; padding-top: 18px; border-top: 1px solid var(--ink); }
.mb-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }
.section-title { font-size: 16px; font-weight: 700; }
.mb-sub { font-size: 13px; color: var(--ink-soft); margin-top: 4px; }
.mb-filters { display: inline-flex; gap: 6px; }
.mb-filter-btn { min-height: 36px; padding: 4px 14px; border-radius: var(--r-pill); border: 1px solid var(--hairline); background: #fff; color: var(--ink-2); font-size: 13px; cursor: pointer; font-family: inherit; }
.mb-filter-btn.on { background: var(--pine); border-color: var(--pine); color: #fff; }
.mb-banner { margin-top: 12px; padding: 10px 14px; border-radius: var(--r-sm); font-size: 14px; }
.mb-list { display: flex; flex-direction: column; gap: 12px; margin-top: 14px; }
.mb-card { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; border: 1px solid var(--hairline); border-radius: var(--r-md); background: #fff; padding: 16px 18px; }
.mb-card-main { flex: 1; min-width: 0; }
.mb-card-top { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.mb-no { font-weight: 700; font-size: 15px; font-variant-numeric: tabular-nums; }
.mb-price { font-family: var(--serif); font-weight: 700; font-size: 17px; margin-left: auto; }
.mb-progress { height: 8px; border-radius: 999px; background: var(--pine-tint); overflow: hidden; margin-top: 12px; }
.mb-progress-fill { height: 100%; background: var(--pine); border-radius: 999px; transition: width 0.2s ease; }
.mb-meta { display: flex; justify-content: space-between; gap: 8px; flex-wrap: wrap; margin-top: 8px; font-size: 13px; color: var(--ink-2); font-variant-numeric: tabular-nums; }
.mb-time { color: var(--ink-3); font-size: 12px; }
.mb-loss { font-size: 12px; color: var(--ochre); margin-top: 4px; }
.mb-items { margin-top: 10px; background: var(--surface-soft); border-radius: var(--r-sm); padding: 8px 12px; font-size: 12px; color: var(--ink-2); }
.mb-item-row { padding: 2px 0; }
.mb-actions { display: flex; flex-direction: column; gap: 8px; flex-shrink: 0; }
.mb-detail-btn { background: none; border: none; color: var(--pine); font-size: 13px; cursor: pointer; min-height: 32px; font-family: inherit; }
.mb-sort-btn { min-height: 40px; white-space: nowrap; }
.sort-overlay { position: fixed; inset: 0; background: rgba(26, 26, 24, 0.4); z-index: 80; display: flex; justify-content: flex-end; }
.sort-drawer { width: min(470px, 100vw); height: 100%; overflow-y: auto; background: var(--paper); box-shadow: -8px 0 30px rgba(0,0,0,0.14); padding: 22px 22px 26px; box-sizing: border-box; display: flex; flex-direction: column; }
.sort-head { display: flex; justify-content: space-between; align-items: flex-start; }
.sort-title { font-size: 20px; font-weight: 700; }
.sort-sub { font-size: 13px; color: var(--ink-2); margin-top: 4px; }
.sort-close { width: 40px; height: 40px; border-radius: 50%; border: 1px solid var(--hairline); background: #fff; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; }
.sort-stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; background: var(--surface-soft); border-radius: var(--r-sm); padding: 12px; margin-top: 16px; }
.sort-stats span { display: block; font-size: 12px; color: var(--ink-2); }
.sort-stats b { display: block; font-size: 16px; margin-top: 4px; font-variant-numeric: tabular-nums; }
.sort-stats b.pine { color: var(--pine); }
.sort-label { font-size: 13px; font-weight: 600; margin: 18px 0 10px; }
.sort-row { border: 1px solid var(--line-soft); background: #fff; border-radius: var(--r-sm); padding: 10px 12px; margin-bottom: 10px; }
.sort-row-top { display: flex; align-items: center; gap: 8px; }
.sort-cat-wrap { flex: 1; min-width: 0; position: relative; }
.sort-cat-btn { width: 100%; min-height: 44px; display: flex; justify-content: space-between; align-items: center; padding: 8px 12px; border: 1px solid var(--hairline); border-radius: var(--r-xs); background: #fff; font-size: 14px; color: var(--ink); cursor: pointer; font-family: inherit; }
.sort-cat-btn:focus-visible { outline: 2px solid var(--pine); outline-offset: 1px; }
.sort-cat-menu { position: absolute; top: calc(100% + 4px); left: 0; right: 0; background: #fff; border: 1px solid var(--hairline); border-radius: var(--r-xs); box-shadow: var(--shadow-pop); max-height: 220px; overflow-y: auto; z-index: 90; }
.sort-cat-opt { display: block; width: 100%; text-align: left; padding: 10px 12px; border: none; background: #fff; font-size: 14px; cursor: pointer; min-height: 42px; font-family: inherit; }
.sort-cat-opt:hover, .sort-cat-opt:focus { background: var(--pine-tint); outline: none; }
.sort-w-box { width: 108px; display: flex; align-items: center; gap: 4px; border: 1px solid var(--hairline); border-radius: var(--r-xs); padding: 0 8px; min-height: 44px; background: #fff; }
.sort-w-box input { width: 100%; min-width: 0; border: none; outline: none; font-size: 15px; font-weight: 600; font-variant-numeric: tabular-nums; background: transparent; }
.sort-w-box span { font-size: 12px; color: var(--ink-3); }
.sort-del { width: 36px; height: 40px; border: none; background: none; font-size: 20px; color: var(--ink-3); cursor: pointer; }
.sort-row-note { font-size: 12px; color: var(--ink-3); margin-top: 6px; }
.sort-add-btn { min-height: 44px; border: 1px dashed var(--hairline); border-radius: var(--r-sm); background: transparent; color: var(--pine); font-size: 14px; font-weight: 600; cursor: pointer; font-family: inherit; }
.sort-loss-box { margin-top: 12px; background: var(--ochre-bg); border-radius: var(--r-sm); padding: 10px 12px; }
.sort-check { display: flex; align-items: center; gap: 10px; background: none; border: none; text-align: left; font-size: 13px; color: var(--ink); cursor: pointer; padding: 4px 0; font-family: inherit; }
.sort-check-box { width: 20px; height: 20px; border: 1.5px solid var(--hairline); border-radius: 4px; background: #fff; display: inline-flex; align-items: center; justify-content: center; font-size: 13px; flex-shrink: 0; }
.sort-check-box.on { background: var(--pine); border-color: var(--pine); color: #fff; }
.sort-summary { margin-top: 14px; background: var(--pine-tint); color: var(--pine-deep); border-radius: var(--r-sm); padding: 12px 14px; font-size: 14px; line-height: 1.8; }
.sort-summary.invalid { background: var(--danger-bg); color: var(--danger); }
.sort-loss-note { font-size: 12px; }
.sort-err { color: var(--danger); font-size: 13px; margin-top: 8px; font-weight: 600; }
.sort-hist-row { font-size: 13px; color: var(--ink-2); padding: 4px 0; }
.sort-foot { margin-top: auto; padding-top: 18px; display: flex; gap: 10px; }
.sort-foot .d-btn { flex: 1; justify-content: center; min-height: 46px; }
@media (max-width: 640px) {
  .mb-card { flex-direction: column; }
  .mb-actions { width: 100%; flex-direction: row; align-items: center; justify-content: space-between; }
  .sort-stats b { font-size: 14px; }
}
</style>
