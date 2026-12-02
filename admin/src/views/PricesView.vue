<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { ElMessage } from "element-plus";

import {
  fetchCategories,
  fetchChanges,
  publishToday,
  saveTodayPrices,
  type CategoriesResponse,
  type CategoryPriceRow,
  type PriceChange,
} from "../api/prices";

const rows = ref<CategoryPriceRow[]>([]);
const published = ref(false);
const priceDate = ref("");
const loading = ref(false);
const loadError = ref(false);
const publishing = ref(false);
const records = ref<PriceChange[]>([]);

// 调价弹窗
const editing = ref<CategoryPriceRow | null>(null);
const newPrice = ref("");
const saving = ref(false);

const WEEKDAYS = ["日", "一", "二", "三", "四", "五", "六"];

const mastDate = computed(() => {
  if (!priceDate.value) return "";
  const d = new Date(`${priceDate.value}T00:00:00`);
  return `${d.getMonth() + 1}月${d.getDate()}日 · 星期${WEEKDAYS[d.getDay()]} · 报价以实际称重日为准`;
});

const groups = computed(() => {
  const order: string[] = [];
  const byParent = new Map<string, CategoryPriceRow[]>();
  for (const row of rows.value) {
    const parent = row.parent_name ?? "其他";
    if (!byParent.has(parent)) {
      byParent.set(parent, []);
      order.push(parent);
    }
    byParent.get(parent)!.push(row);
  }
  return order.map((parent_name) => ({ parent_name, items: byParent.get(parent_name)! }));
});

function fmtPrice(p: string | null): string {
  if (p === null) return "";
  const n = Number(p);
  return Number.isInteger(n) ? String(n) : n.toFixed(2);
}

function deltaOf(row: CategoryPriceRow): { text: string; cls: string } {
  if (row.unit_price === null || row.prev_price === null) return { text: "—", cls: "delta-flat" };
  const d = Math.round((Number(row.unit_price) - Number(row.prev_price)) * 100) / 100;
  if (d > 0) return { text: `▲ +${d.toFixed(2)}`, cls: "delta-up" };
  if (d < 0) return { text: `▼ -${Math.abs(d).toFixed(2)}`, cls: "delta-down" };
  return { text: "— 平", cls: "delta-flat" };
}

function fmtRecordTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function applyBody(body: CategoriesResponse) {
  rows.value = body.items;
  published.value = body.published;
  priceDate.value = body.date;
}

async function load() {
  loading.value = true;
  loadError.value = false;
  try {
    applyBody(await fetchCategories());
  } catch {
    loadError.value = true;
    rows.value = [];
  } finally {
    loading.value = false;
  }
}

async function loadRecords() {
  try {
    records.value = await fetchChanges();
  } catch {
    ElMessage.error("调价记录加载失败");
  }
}

async function onPublish() {
  publishing.value = true;
  try {
    applyBody(await publishToday());
    ElMessage.success("今日价目已发布，小程序即时生效");
  } catch {
    ElMessage.error("发布失败，请稍后重试");
  } finally {
    publishing.value = false;
  }
}

function openEdit(row: CategoryPriceRow) {
  editing.value = row;
  newPrice.value = row.unit_price === null ? "" : fmtPrice(row.unit_price);
}

function closeEdit() {
  if (!saving.value) editing.value = null;
}

async function confirmEdit() {
  if (!editing.value) return;
  const text = newPrice.value.trim();
  if (!/^\d+(\.\d{1,2})?$/.test(text) || Number(text) <= 0) {
    ElMessage.warning("请输入大于 0、最多两位小数的价格");
    return;
  }
  saving.value = true;
  try {
    const body = await saveTodayPrices([
      { category_id: editing.value.category_id, unit_price: Number(text).toFixed(2) },
    ]);
    applyBody(body);
    editing.value = null;
    ElMessage.success("调价已生效");
    await loadRecords();
  } catch {
    ElMessage.error("保存失败，请稍后重试");
  } finally {
    saving.value = false;
  }
}

defineExpose({ rows, published, records, editing, newPrice, saving });

onMounted(() => {
  load();
  loadRecords();
});
</script>

<template>
  <div class="prices-page">
    <!-- 报头式价目头：标题 + 日期 + 徽记一行排开，上下双细线 -->
    <div class="masthead">
      <div class="mast-left">
        <span class="mast-title">今日价目</span>
        <span class="mast-date">{{ mastDate }}</span>
      </div>
      <span class="mast-badge">{{ published ? "已发布" : "待发布" }}</span>
    </div>

    <div class="head-row">
      <button
        v-if="!published"
        class="btn-publish"
        :disabled="publishing"
        @click="onPublish"
      >
        发布今日价目
      </button>
      <button v-else class="btn-publish-done" disabled>已发布</button>
      <span class="publish-note">
        {{ published ? "已发布 · 小程序与问一问已生效" : "发布后小程序与问一问即时生效" }}
      </span>
    </div>

    <div v-if="loadError" class="state">价目加载失败，请确认后端已启动</div>
    <div v-else-if="!loading && rows.length === 0" class="state">暂无品类，请先运行种子脚本</div>

    <div v-else class="table" v-loading="loading">
      <div class="tr-head">
        <span class="c-name">品类</span>
        <span class="c-mode">计价方式</span>
        <span class="c-price">今日价</span>
        <span class="c-prev">昨日价</span>
        <span class="c-delta">涨跌 · 较昨日</span>
        <span class="c-op">操作</span>
      </div>
      <div v-for="g in groups" :key="g.parent_name">
        <div class="cat-row">{{ g.parent_name }}</div>
        <div v-for="row in g.items" :key="row.category_id" class="tr">
          <span class="c-name">{{ row.name }}</span>
          <span class="c-mode">{{ row.pricing_type === "unit" ? "按件 / 台" : "按重 / kg" }}</span>
          <span class="c-price">
            <span v-if="row.unit_price" class="serif-amt price-now">¥{{ fmtPrice(row.unit_price) }}</span>
            <span v-else class="unpriced">未定价</span>
          </span>
          <span class="c-prev">
            <span v-if="row.prev_price" class="serif-amt">¥{{ fmtPrice(row.prev_price) }}</span>
            <span v-else>—</span>
          </span>
          <span class="c-delta" :class="deltaOf(row).cls">{{ deltaOf(row).text }}</span>
          <span class="c-op">
            <button class="op-btn" :disabled="saving" @click="openEdit(row)">
              {{ row.unit_price === null ? "定价" : "调价" }}
            </button>
          </span>
        </div>
      </div>
    </div>

    <div class="record-head">调价记录</div>
    <div v-if="records.length === 0" class="record-empty">暂无调价记录</div>
    <div v-for="(r, i) in records" :key="i" class="record-row">
      <span class="record-time">{{ fmtRecordTime(r.changed_at) }}</span>
      <span>{{ r.category_name }}</span>
      <span class="serif-amt record-change">¥{{ fmtPrice(r.old_price) }} → ¥{{ fmtPrice(r.new_price) }}</span>
    </div>

    <!-- 调价弹窗 -->
    <div v-if="editing" class="modal-overlay" @click="closeEdit">
      <div class="modal-box" @click.stop>
        <div class="modal-title">{{ editing.unit_price === null ? "定价" : "调价" }} · {{ editing.name }}</div>
        <div class="modal-label">当前今日价</div>
        <div class="modal-current serif-amt">
          {{ editing.unit_price === null ? "未定价" : `¥ ${fmtPrice(editing.unit_price)} / ${editing.unit}` }}
        </div>
        <div class="modal-label">新价格（¥ / {{ editing.pricing_type === "unit" ? "台" : "kg" }}）</div>
        <input
          v-model="newPrice"
          class="price-input serif-amt"
          type="text"
          inputmode="decimal"
          placeholder="0.00"
          :disabled="saving"
          @keyup.enter="confirmEdit"
        />
        <div class="modal-note">确认后即时生效，小程序与问一问同步更新</div>
        <div class="modal-btn-row">
          <button class="modal-btn modal-btn-ok" :disabled="saving" @click="confirmEdit">确认调价</button>
          <button class="modal-btn modal-btn-cancel" :disabled="saving" @click="closeEdit">取消</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 与原型 dir-1-admin 价目表模块一致：报头双细线 / 分组细线表 / 衬线金额 */
.prices-page {
  background: var(--paper);
  min-height: 100%;
  padding: 28px 32px 36px;
  color: var(--ink);
}

.masthead {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-top: 20px;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--ink);
}

.mast-left {
  display: flex;
  align-items: baseline;
  gap: 16px;
}

.mast-title {
  font-size: 20px;
  font-weight: 400;
  letter-spacing: 0.12em;
}

.mast-date {
  font-size: 13px;
  color: var(--ink-soft);
  letter-spacing: 0.08em;
}

.mast-badge {
  display: inline-flex;
  align-items: center;
  height: 28px;
  padding: 0 12px;
  border: 1px solid var(--hairline);
  font-size: 12px;
  color: var(--ink-soft);
  letter-spacing: 0.2em;
  border-radius: var(--radius-pill);
}

.head-row {
  display: flex;
  align-items: center;
  gap: 18px;
  margin-top: 20px;
}

.btn-publish {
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

.btn-publish:active {
  filter: brightness(0.92);
}

.btn-publish:disabled {
  opacity: 0.6;
  cursor: default;
}

.btn-publish-done {
  height: 44px;
  padding: 0 24px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--hairline);
  background: transparent;
  color: var(--ink-soft);
  font-size: 14px;
  letter-spacing: 0.15em;
  flex-shrink: 0;
  border-radius: var(--radius-control);
  cursor: default;
}

.publish-note {
  font-size: 14px;
  color: var(--ink-soft);
}

.state {
  margin-top: 40px;
  font-size: 14px;
  color: var(--ink-soft);
}

.table {
  margin-top: 24px;
}

.tr-head {
  display: flex;
  align-items: baseline;
  padding: 0 0 10px;
  border-bottom: 1px solid var(--ink);
  font-size: 12px;
  color: var(--ink-soft);
  letter-spacing: 0.15em;
}

.cat-row {
  font-size: 12px;
  color: var(--ink-soft);
  letter-spacing: 0.25em;
  padding: 18px 0 6px;
}

.tr {
  display: flex;
  align-items: center;
  min-height: 56px;
  border-bottom: 1px solid var(--hairline-soft);
  font-size: 14px;
}

.c-name {
  flex: 2;
  min-width: 0;
}

.c-mode {
  flex: 1;
  color: var(--ink-soft);
  font-size: 14px;
}

.c-price {
  flex: 1;
  text-align: right;
}

.price-now {
  font-weight: 600;
  font-size: 16px;
}

.unpriced {
  color: var(--ink-soft);
}

.c-prev {
  flex: 1;
  color: var(--ink-soft);
  text-align: right;
}

.c-delta {
  flex: 1;
  font-size: 14px;
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.delta-up {
  color: var(--pine);
}

.delta-down {
  color: var(--ink);
}

.delta-flat {
  color: var(--ink-soft);
}

.c-op {
  width: 96px;
  flex-shrink: 0;
  display: flex;
  justify-content: flex-end;
}

.op-btn {
  height: 44px;
  padding: 0 18px;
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
  transition: color 40ms ease-out, background-color 100ms ease-out, border-color 40ms ease-out;
}

.op-btn:active {
  background: var(--ink);
  color: var(--paper);
}

.op-btn:disabled {
  opacity: 0.5;
  cursor: default;
}

.record-head {
  font-size: 12px;
  color: var(--ink-soft);
  letter-spacing: 0.25em;
  margin-top: 34px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--ink);
}

.record-empty {
  padding: 12px 0;
  font-size: 14px;
  color: var(--ink-soft);
}

.record-row {
  display: flex;
  align-items: baseline;
  gap: 14px;
  padding: 12px 0;
  border-bottom: 1px solid var(--hairline-soft);
  font-size: 14px;
}

.record-time {
  color: var(--ink-soft);
  font-size: 12px;
  width: 96px;
  flex-shrink: 0;
  font-variant-numeric: tabular-nums;
}

.record-change {
  color: var(--ink);
}

/* 调价弹窗：原型 AdminModal —— 纸白底、墨线框、R2 */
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

.modal-current {
  font-size: 22px;
  margin-top: 6px;
}

.price-input {
  width: 100%;
  border: none;
  border-bottom: 1px solid var(--hairline);
  background: transparent;
  font-size: 22px;
  padding: 6px 0;
  color: var(--ink);
  margin-top: 2px;
  border-radius: var(--radius-control);
  outline: none;
  box-sizing: border-box;
}

.price-input:focus {
  border-bottom-color: var(--ink);
}

.modal-note {
  font-size: 12px;
  color: var(--ink-soft);
  margin-top: 10px;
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

.modal-btn-cancel {
  border: 1px solid var(--ink);
  color: var(--ink);
}

.modal-btn:disabled {
  opacity: 0.6;
  cursor: default;
}
</style>
