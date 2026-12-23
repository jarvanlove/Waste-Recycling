<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import {
  fetchCategories,
  fetchChanges,
  saveTodayPrices,
  type CategoriesResponse,
  type CategoryPriceRow,
  type PriceChange,
} from "../api/prices";
import { useIsMobile } from "../utils/useMedia";

const isMobile = useIsMobile(768);
const rows = ref<CategoryPriceRow[]>([]);
const drafts = ref<Record<number, string>>({});
const priceDate = ref("");
const effectiveDate = ref("");
const loading = ref(false);
const loadError = ref(false);
const saving = ref(false);
const records = ref<PriceChange[]>([]);
const notice = ref<{ kind: "ok" | "err"; text: string } | null>(null);
const activeGroup = ref("全部");

function normPriceText(v: string): string {
  const t = v.trim();
  if (!/^\d+(\.\d{1,2})?$/.test(t) || Number(t) <= 0) return t;
  return Number(t).toFixed(2);
}

function draftOf(row: CategoryPriceRow): string {
  return drafts.value[row.category_id] ?? "";
}

function baseDraft(row: CategoryPriceRow): string {
  return row.unit_price === null ? "" : Number(row.unit_price).toFixed(2);
}

const changedRows = computed(() => rows.value.filter((r) => normPriceText(draftOf(r)) !== baseDraft(r)));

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
  return order
    .filter((p) => activeGroup.value === "全部" || p === activeGroup.value)
    .map((parent_name) => ({ parent_name, items: byParent.get(parent_name)! }));
});

const allGroupNames = computed(() => {
  const set: string[] = [];
  for (const r of rows.value) {
    const p = r.parent_name ?? "其他";
    if (!set.includes(p)) set.push(p);
  }
  return set;
});

function formatMd(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(`${iso}T00:00:00`);
  return Number.isNaN(d.getTime()) ? iso : `${d.getMonth() + 1}月${d.getDate()}日`;
}

const effectiveBadge = computed(() => {
  const d = formatMd(effectiveDate.value || priceDate.value);
  const updatedToday =
    !!priceDate.value && !!effectiveDate.value && priceDate.value === effectiveDate.value;
  return updatedToday ? `今日价已更新 ${d} · 改价即生效` : `今日沿用 ${d} 价目 · 改价即生效`;
});

function fmt2(v: string | null | undefined): string {
  if (v === null || v === undefined || v === "") return "—";
  const n = Number(v);
  return Number.isFinite(n) ? n.toFixed(2) : "—";
}

function deltaOf(row: CategoryPriceRow): { text: string; cls: string } {
  const rawDraft = draftOf(row).trim();
  const cur = rawDraft !== "" && Number.isFinite(Number(rawDraft)) ? Number(rawDraft) : null;
  if (cur === null || row.prev_price === null || Number(row.prev_price) === 0) return { text: "平", cls: "delta-flat" };
  const d = Math.round((cur - Number(row.prev_price)) * 100) / 100;
  if (d > 0) return { text: `▲ +${d.toFixed(2)}`, cls: "delta-up" };
  if (d < 0) return { text: `▼ -${Math.abs(d).toFixed(2)}`, cls: "delta-down" };
  return { text: "平", cls: "delta-flat" };
}

function fmtRecordTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/* ---------- 调价记录：前端筛选（方向/品类名关键字）+ 分页 ---------- */
const recordFilter = ref<"all" | "up" | "down">("all");
const recordKeyword = ref("");
const recordPage = ref(1);
const RECORD_PAGE_SIZE = 10;

const filteredRecords = computed(() => {
  const kw = recordKeyword.value.trim();
  return records.value.filter((r) => {
    if (recordFilter.value === "up" && !(Number(r.new_price) > Number(r.old_price))) return false;
    if (recordFilter.value === "down" && !(Number(r.new_price) < Number(r.old_price))) return false;
    if (kw && !r.category_name.includes(kw)) return false;
    return true;
  });
});

const recordPageCount = computed(() => Math.max(1, Math.ceil(filteredRecords.value.length / RECORD_PAGE_SIZE)));

const pagedRecords = computed(() => {
  const start = (recordPage.value - 1) * RECORD_PAGE_SIZE;
  return filteredRecords.value.slice(start, start + RECORD_PAGE_SIZE);
});

const recordCountText = computed(
  () => `共 ${filteredRecords.value.length} 条 · 当前显示 ${pagedRecords.value.length} 条`,
);

function setRecordFilter(f: "all" | "up" | "down") {
  recordFilter.value = f;
  recordPage.value = 1;
}

watch(recordKeyword, () => {
  recordPage.value = 1;
});

function applyBody(body: CategoriesResponse) {
  rows.value = body.items;
  priceDate.value = body.date;
  effectiveDate.value = body.effective_date || body.date;
  const next: Record<number, string> = {};
  for (const r of body.items) next[r.category_id] = baseDraft(r);
  drafts.value = next;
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
    notice.value = { kind: "err", text: "调价记录加载失败" };
  }
}

function discardChanges() {
  if (saving.value) return;
  const next: Record<number, string> = {};
  for (const r of rows.value) next[r.category_id] = baseDraft(r);
  drafts.value = next;
  notice.value = null;
}

function fillPrevPrices() {
  if (saving.value) return;
  const next = { ...drafts.value };
  let filled = 0;
  for (const r of rows.value) {
    if (r.prev_price !== null && r.prev_price !== undefined) {
      next[r.category_id] = Number(r.prev_price).toFixed(2);
      filled++;
    }
  }
  drafts.value = next;
  notice.value = {
    kind: "ok",
    text: filled > 0
      ? `已填入昨日价草稿（${filled} 项），确认无误后点「保存全部修改」生效`
      : "暂无可沿用的昨日价，请手动输入后保存",
  };
}

async function onSaveAll() {
  if (saving.value || changedRows.value.length === 0) return;
  for (const r of changedRows.value) {
    const t = draftOf(r).trim();
    if (!/^\d+(\.\d{1,2})?$/.test(t) || Number(t) <= 0) {
      notice.value = { kind: "err", text: `「${r.name}」价格无效：请输入大于 0、最多两位小数的价格` };
      return;
    }
  }
  saving.value = true;
  notice.value = null;
  const payload = changedRows.value.map((r) => ({
    category_id: r.category_id,
    unit_price: Number(draftOf(r).trim()).toFixed(2),
  }));
  try {
    applyBody(await saveTodayPrices(payload));
    notice.value = { kind: "ok", text: `已保存，小程序端立即生效（本次更新 ${payload.length} 项）` };
    await loadRecords();
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
    notice.value = { kind: "err", text: typeof detail === "string" ? detail : "保存失败，请稍后重试" };
  } finally {
    saving.value = false;
  }
}

onMounted(() => {
  load();
  loadRecords();
});
</script>

<template>
  <div class="prices-root">
    <div class="d-topbar">
      <div>
        <div class="d-title">今日价目</div>
        <div class="d-sub">直接在表格里改价，保存即全员生效（每天自动沿用最近价目，无需再点发布）</div>
      </div>
      <div class="prices-top-ops">
        <span class="u-badge u-badge-pine effective-badge">{{ effectiveBadge }}</span>
        <button type="button" class="d-btn d-btn-o prev-btn" :disabled="saving || loading" @click="fillPrevPrices">按昨日价填入</button>
      </div>
    </div>

    <div class="prices-body">
      <div v-if="notice" :class="notice.kind === 'ok' ? 'u-banner-ok' : 'u-banner-err'" :role="notice.kind === 'ok' ? 'status' : 'alert'" class="prices-banner">
        {{ notice.text }}
      </div>

      <div v-if="isMobile && allGroupNames.length > 1" class="group-chips" role="group" aria-label="品类大类筛选">
        <button type="button" class="u-chip" :class="{ on: activeGroup === '全部' }" @click="activeGroup = '全部'">全部</button>
        <button v-for="g in allGroupNames" :key="g" type="button" class="u-chip" :class="{ on: activeGroup === g }" @click="activeGroup = g">{{ g }}</button>
      </div>

      <div v-if="loadError" class="u-banner-err" role="alert">价目加载失败，请确认后端已启动</div>
      <div v-else-if="loading" class="loading-hint">正在加载价目…</div>
      <div v-else-if="rows.length === 0" class="loading-hint">暂无品类，请先到设置页添加品类</div>

      <!-- 桌面表格行内改价 -->
      <div v-else-if="!isMobile" class="d-card price-table-wrap">
        <div class="pt-toolbar">
          <div class="group-chips" role="group" aria-label="品类大类筛选">
            <button type="button" class="u-chip" :class="{ on: activeGroup === '全部' }" @click="activeGroup = '全部'">全部</button>
            <button v-for="g in allGroupNames" :key="g" type="button" class="u-chip" :class="{ on: activeGroup === g }" @click="activeGroup = g">{{ g }}</button>
          </div>
          <div class="pt-tip">提示：白色框可直接改价，<span class="pt-tip-pine">浅绿底行</span>为已修改未保存</div>
        </div>
        <table class="tbl">
          <thead>
            <tr>
              <th>品类</th>
              <th>所属大类</th>
              <th>计价单位</th>
              <th>今日执行价（元）</th>
              <th>昨日价</th>
              <th>涨跌对比</th>
              <th>状态</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in groups.flatMap(g => g.items)" :key="row.category_id" :class="{ 'row-mod': normPriceText(draftOf(row)) !== baseDraft(row) }">
              <td class="td-name">{{ row.name }}</td>
              <td class="td-muted">{{ row.parent_name || "其他" }}</td>
              <td class="td-unit">{{ row.pricing_type === "unit" ? `元/${row.unit || "台"}` : "元/kg" }}</td>
              <td class="td-price">
                <div class="inline-price-box">
                  <span class="yen">¥</span>
                  <input
                    v-model="drafts[row.category_id]"
                    class="price-inline-input"
                    type="text"
                    inputmode="decimal"
                    placeholder="未定价"
                    :aria-label="`${row.name} 今日价`"
                    :disabled="saving"
                  />
                </div>
              </td>
              <td class="td-prev">{{ row.prev_price === null ? "—" : `¥${fmt2(row.prev_price)}` }}</td>
              <td><span :class="deltaOf(row).cls">{{ deltaOf(row).text }}</span></td>
              <td>
                <span v-if="normPriceText(draftOf(row)) !== baseDraft(row)" class="mod-status">● 已修改待保存</span>
                <span v-else-if="draftOf(row).trim() === ''" class="td-muted">未定价</span>
                <span v-else class="unchanged-status">未改动</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- 手机卡片行内改价 -->
      <div v-else class="price-cards">
        <template v-for="g in groups" :key="g.parent_name">
          <div class="cat-group-title">{{ g.parent_name }}</div>
          <div v-for="row in g.items" :key="row.category_id" class="price-card d-card" :class="{ 'row-mod': normPriceText(draftOf(row)) !== baseDraft(row) }">
            <div class="pc-head">
              <div>
                <div class="td-name">{{ row.name }}</div>
                <div class="d-sub">{{ row.pricing_type === "unit" ? `按件 / ${row.unit || "台"}` : "按重 / kg" }} · 昨日 {{ row.prev_price === null ? "—" : `¥${fmt2(row.prev_price)}` }} <span :class="deltaOf(row).cls">{{ deltaOf(row).text }}</span></div>
              </div>
              <span v-if="normPriceText(draftOf(row)) !== baseDraft(row)" class="u-badge u-badge-pine">已修改</span>
            </div>
            <div class="inline-price-box pc-box">
              <span class="yen">¥</span>
              <input
                v-model="drafts[row.category_id]"
                class="price-inline-input"
                type="text"
                inputmode="decimal"
                placeholder="未定价，请输入"
                :aria-label="`${row.name} 今日价`"
                :disabled="saving"
              />
              <span class="per-unit">/{{ row.unit || "kg" }}</span>
            </div>
          </div>
        </template>
      </div>

      <!-- 底部吸底批量保存条：仅在有未保存修改时出现，避免遮挡首屏末行 -->
      <div v-if="changedRows.length > 0" class="save-bar" data-test="save-bar">
        <div class="save-bar-info">
          已修改 <b>{{ changedRows.length }}</b> 项：{{ changedRows.slice(0, 4).map(r => r.name).join("、") }}<template v-if="changedRows.length > 4"> 等</template>
        </div>
        <div class="save-bar-btns">
          <button type="button" class="d-btn d-btn-o discard-btn" :disabled="saving || changedRows.length === 0" @click="discardChanges">放弃修改</button>
          <button type="button" class="d-btn d-btn-p save-all-btn" :disabled="saving || changedRows.length === 0" @click="onSaveAll">
            {{ saving ? "保存中…" : `保存全部修改（${changedRows.length}）` }}
          </button>
        </div>
      </div>

      <div class="record-card d-card">
        <div class="record-head">
          <span>调价记录</span>
          <span class="record-count" data-test="record-count">{{ recordCountText }}</span>
        </div>
        <div class="record-filters">
          <div class="group-chips record-chips" role="group" aria-label="调价方向筛选">
            <button type="button" class="u-chip" :class="{ on: recordFilter === 'all' }" @click="setRecordFilter('all')">全部</button>
            <button type="button" class="u-chip" :class="{ on: recordFilter === 'up' }" @click="setRecordFilter('up')">涨价</button>
            <button type="button" class="u-chip" :class="{ on: recordFilter === 'down' }" @click="setRecordFilter('down')">降价</button>
          </div>
          <div class="u-input record-kw">
            <input
              v-model="recordKeyword"
              type="text"
              placeholder="按品类名筛选"
              aria-label="按品类名筛选调价记录"
            />
          </div>
        </div>
        <div v-if="pagedRecords.length === 0" class="record-empty" data-test="record-empty">
          {{ records.length === 0 ? "暂无调价记录" : "没有符合条件的调价记录" }}
        </div>
        <div v-for="(r, i) in pagedRecords" :key="i" class="record-row">
          <span class="record-time">{{ fmtRecordTime(r.changed_at) }}</span>
          <span class="record-cat">{{ r.category_name }}</span>
          <span class="record-change">¥{{ fmt2(r.old_price) }} → ¥{{ fmt2(r.new_price) }}</span>
        </div>
        <div v-if="recordPageCount > 1" class="record-pager">
          <button type="button" class="d-btn d-btn-o pager-btn" :disabled="recordPage <= 1" @click="recordPage--">上一页</button>
          <span class="pager-info" data-test="record-page-info">第 {{ recordPage }} / {{ recordPageCount }} 页</span>
          <button type="button" class="d-btn d-btn-o pager-btn" :disabled="recordPage >= recordPageCount" @click="recordPage++">下一页</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.prices-root { background: var(--board); min-height: 100%; }
.prices-top-ops { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.effective-badge { padding: 7px 12px; font-size: 13px; }
.prev-btn { min-height: 38px; height: 38px; }
.prices-body { padding: 18px 24px 110px; }
.prices-banner { margin-bottom: 14px; }

.group-chips { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 14px; }
.u-chip.on, .u-chip.u-chip-solid { background: var(--pine); color: #fff; border-color: var(--pine); }
.loading-hint { padding: 28px 0; font-size: 14px; color: var(--ink-3); }

.price-table-wrap { overflow-x: auto; padding-bottom: 4px; }
.pt-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 16px 18px 12px; flex-wrap: wrap; }
.pt-toolbar .group-chips { margin-bottom: 0; }
.pt-tip { font-size: 12px; color: var(--ink-3); }
.pt-tip-pine { color: var(--pine); font-weight: 600; }
.td-unit { color: var(--ink-2); font-size: 13px; white-space: nowrap; }
.mod-status { color: var(--pine); font-size: 12px; font-weight: 600; white-space: nowrap; }
.unchanged-status { color: var(--ink-3); font-size: 12px; }
.tbl { width: 100%; border-collapse: collapse; font-size: 14px; }
.tbl th { text-align: left; font-size: 12px; font-weight: 600; color: var(--ink-3); padding: 14px 16px 10px; border-bottom: 1px solid var(--line); white-space: nowrap; }
.th-price { text-align: left; }
.group-tr td { background: var(--surface-soft); font-size: 12px; font-weight: 600; color: var(--ink-3); padding: 7px 16px; }
.tbl td { padding: 10px 16px; border-bottom: 1px solid var(--line-soft); }
.tbl tr:last-child td { border-bottom: none; }
/* 已修改行：柔和浅绿底 + 左侧 3px 松绿竖条，与页面提示「浅绿底行」一致 */
tr.row-mod td { background: #e6f0e8; }
tr.row-mod td:first-child { box-shadow: inset 3px 0 0 var(--pine); }
.td-name { font-weight: 600; }
.td-muted { color: var(--ink-3); font-size: 13px; white-space: nowrap; }
.td-prev { color: var(--ink-2); font-variant-numeric: tabular-nums; white-space: nowrap; }

.inline-price-box { display: inline-flex; align-items: center; gap: 6px; background: #fff; border: 1px solid var(--hairline); border-radius: 10px; padding: 0 10px; height: 40px; min-width: 168px; }
tr.row-mod .inline-price-box { border-color: var(--pine); box-shadow: 0 0 0 2px rgba(47, 93, 58, 0.1); }
.inline-price-box:focus-within { border-color: var(--pine); box-shadow: 0 0 0 3px rgba(47, 93, 58, 0.12); }
.yen { color: var(--ink-2); font-weight: 600; }
.price-inline-input { border: none; outline: none; background: transparent; width: 110px; min-width: 0; font-size: 17px; font-weight: 700; color: var(--ink); font-variant-numeric: tabular-nums; height: 100%; }
.per-unit { font-size: 12px; color: var(--ink-3); }

.delta-up { color: var(--pine); font-weight: 600; font-size: 13px; white-space: nowrap; }
.delta-down { color: var(--ochre); font-weight: 600; font-size: 13px; white-space: nowrap; }
.delta-flat { color: var(--ink-3); font-size: 13px; }
.price-card .d-sub > span { margin-left: 4px; }

.save-bar {
  position: sticky; bottom: 12px; z-index: 12;
  margin-top: 12px;
  background: rgba(255, 255, 255, 0.98); border: 1px solid var(--line); border-radius: 14px;
  box-shadow: 0 8px 28px rgba(26, 26, 24, 0.10);
  padding: 12px 16px; display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
}
.save-bar-info { font-size: 13px; color: var(--ink-2); min-width: 0; }
.save-bar-info b { color: var(--pine); font-size: 16px; }
.save-bar-btns { display: flex; gap: 10px; flex-wrap: wrap; }

.record-card { margin-top: 22px; padding: 16px 18px; }
.record-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; font-size: 15px; font-weight: 700; padding-bottom: 10px; border-bottom: 1px solid var(--line); flex-wrap: wrap; }
.record-count { font-size: 12px; font-weight: 500; color: var(--ink-3); }
.record-filters { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 12px 0 4px; flex-wrap: wrap; }
.record-chips { margin-bottom: 0; }
.record-kw { width: 220px; max-width: 100%; }
.record-pager { display: flex; align-items: center; justify-content: center; gap: 14px; padding-top: 14px; }
.pager-btn { min-height: 38px; height: 38px; padding: 0 16px; }
.pager-btn:disabled { opacity: 0.55; }
.pager-info { font-size: 13px; color: var(--ink-3); font-variant-numeric: tabular-nums; }
.record-empty { padding: 12px 0; font-size: 13px; color: var(--ink-3); }
.record-row { display: flex; align-items: center; gap: 14px; padding: 10px 0; border-bottom: 1px solid var(--line-soft); font-size: 14px; flex-wrap: wrap; }
.record-row:last-child { border-bottom: none; }
.record-time { color: var(--ink-3); font-size: 12px; width: 92px; flex-shrink: 0; font-variant-numeric: tabular-nums; }
.record-cat { font-weight: 600; }
.record-change { color: var(--pine); font-weight: 600; font-variant-numeric: tabular-nums; }

.price-cards { display: flex; flex-direction: column; gap: 10px; }
.cat-group-title { font-size: 12px; font-weight: 700; color: var(--ink-3); margin-top: 4px; }
.price-card { padding: 12px 14px; }
.price-card.row-mod { background: #e6f0e8; border-color: rgba(47, 93, 58, 0.3); }
.pc-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; margin-bottom: 10px; }
.pc-box { width: 100%; box-sizing: border-box; }
.pc-box .price-inline-input { flex: 1; }

@media (max-width: 768px) {
  .prices-body { padding: 12px; }
  .save-bar { bottom: 6px; padding: 10px 12px; }
  .save-bar-btns { width: 100%; }
  .save-bar-btns .discard-btn { flex: 1; }
  .save-bar-btns .save-all-btn { flex: 2; }
}
</style>
