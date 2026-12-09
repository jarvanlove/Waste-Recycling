<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { fetchInventory, type Inventory, type InventoryItem } from "../api/inventory";

const data = ref<Inventory | null>(null);
const errorMsg = ref("");
const loading = ref(false);

const now = new Date();
const dateNote = `${now.getMonth() + 1}月${now.getDate()}日`;

let reloadSeq = 0; // 只允许最新一轮 GET 更新页面（防旧响应盖新）
async function reload() {
  const my = ++reloadSeq;
  loading.value = true;
  try {
    const resp = await fetchInventory();
    if (my === reloadSeq) {
      data.value = resp;
      errorMsg.value = "";
    }
  } finally {
    if (my === reloadSeq) loading.value = false;
  }
}
function onRetry() {
  reload().catch(() => {
    errorMsg.value = "库存加载失败，请重试";
  });
}
onMounted(onRetry);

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

      <!-- 最近流水（入库 + 出库，0.11.0 起双向） -->
      <template v-if="data.recent.length > 0">
        <div class="section-head">最近流水</div>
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
      </template>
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
  font-size: 11px;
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
  font-size: 11px;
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
</style>
