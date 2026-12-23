<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from "vue";
import { fetchInventory, type FlowDirection, type Inventory, type InventoryItem } from "../api/inventory";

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
onMounted(() => {
  onRetry();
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
</style>
