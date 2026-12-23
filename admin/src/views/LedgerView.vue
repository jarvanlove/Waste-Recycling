<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from "vue";
import {
  createSale, exportLedgerCsv, fetchLedger,
  type Ledger, type LedgerKind, type LedgerQuery,
} from "../api/ledger";
import { fetchCategoryList, type CategoryItem } from "../api/categories";

const ledger = ref<Ledger | null>(null);
const errorMsg = ref("");
const paidNotice = ref(""); // 入账回执：页级提示，不依赖刷新成功

// 卖货登记弹窗（有意差异：原型为静态示例数据无录入入口）
const saleOpen = ref(false);
const saleAmount = ref("");
const saleMemo = ref("");
const saleMethod = ref<"wechat_transfer" | "cash">("wechat_transfer");
const saleMsg = ref("");
const saving = ref(false);
// 挂品类 = 卖货同时记出库流水（0.11.0）；null = 纯记账不碰库存
// 自绘下拉（UI 铁律：禁原生 select）：button + listbox，方向键/Enter/Esc 键盘可达
const saleCategories = ref<CategoryItem[] | null>(null);
const saleCatError = ref(false); // 品类加载失败：弹窗内提示，重新打开弹窗自动重试
const saleCategoryId = ref<number | null>(null);
const saleWeight = ref("");
const saleQuantity = ref("");
const saleCatOpen = ref(false);
const saleCatIndex = ref(0);
const saleCatBtn = ref<HTMLButtonElement | null>(null);
const saleCatMenu = ref<HTMLDivElement | null>(null);

const catOptions = computed(() => [
  { id: null as number | null, name: "不关联品类（只记收入）" },
  ...leafCategories.value.map((c) => ({ id: c.id as number | null, name: c.name })),
]);

function catOptionEls(): HTMLButtonElement[] {
  return Array.from(saleCatMenu.value?.querySelectorAll("button") ?? []);
}

function chooseCat(id: number | null) {
  saleCategoryId.value = id;
  saleCatOpen.value = false;
  saleCatBtn.value?.focus();
}

function syncCatIndex() {
  const i = catOptions.value.findIndex((o) => o.id === saleCategoryId.value);
  saleCatIndex.value = i >= 0 ? i : 0;
}

async function openCatMenu() {
  syncCatIndex();
  saleCatOpen.value = true;
  await nextTick();
  catOptionEls()[saleCatIndex.value]?.focus();
}

function closeCatMenu() {
  saleCatOpen.value = false;
  saleCatBtn.value?.focus();
}

function onCatBtnKeydown(e: KeyboardEvent) {
  if (e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    if (saleCatOpen.value) closeCatMenu();
    else void openCatMenu();
  } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    void openCatMenu();
  } else if (e.key === "Escape" && saleCatOpen.value) {
    closeCatMenu();
  }
}

function onCatOptionKeydown(e: KeyboardEvent) {
  const len = catOptions.value.length;
  if (e.key === "ArrowDown") {
    e.preventDefault();
    const els = catOptionEls();
    const cur = els.indexOf(e.target as HTMLButtonElement);
    saleCatIndex.value = ((cur >= 0 ? cur : saleCatIndex.value) + 1) % len;
    els[saleCatIndex.value]?.focus();
  } else if (e.key === "ArrowUp") {
    e.preventDefault();
    const els = catOptionEls();
    const cur = els.indexOf(e.target as HTMLButtonElement);
    saleCatIndex.value = ((cur >= 0 ? cur : saleCatIndex.value) - 1 + len) % len;
    els[saleCatIndex.value]?.focus();
  } else if (e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    // 以事件源（聚焦中的选项）为准，而非 saleCatIndex —— Tab 移焦点不改 index（对抗审查 0.11.0）
    const idx = catOptionEls().indexOf(e.target as HTMLButtonElement);
    chooseCat(catOptions.value[idx >= 0 ? idx : saleCatIndex.value].id);
  } else if (e.key === "Escape") {
    e.preventDefault();
    closeCatMenu();
  }
}

function onCatWrapFocusout(e: FocusEvent) {
  const next = e.relatedTarget as HTMLElement | null;
  if (next && (next === saleCatBtn.value || saleCatMenu.value?.contains(next))) return;
  saleCatOpen.value = false;
}

const now = new Date();
const dateNote = `${now.getMonth() + 1}月${now.getDate()}日`;

let reloadSeq = 0; // 只允许最新一轮 GET 更新页面（防旧响应盖新）
const loading = ref(false);
async function reload() {
  const my = ++reloadSeq;
  loading.value = true;
  try {
    const data = await fetchLedger({
      ...appliedRange.value,
      kind: kind.value,
      page: page.value,
      page_size: pageSize,
    });
    if (my === reloadSeq) {
      ledger.value = data;
      errorMsg.value = "";
    }
  } catch {
    if (my === reloadSeq) errorMsg.value = "流水账加载失败，请刷新重试";
  } finally {
    if (my === reloadSeq) loading.value = false;
  }
}
onMounted(() => {
  void reload();
});

// 0.18.0：台账筛选（预设 + 自定义 YYYY-MM-DD 文本，避开原生日期控件外观）+ 分页 + CSV 导出
type PresetKey = "today" | "7d" | "month" | "all" | "custom";
const preset = ref<PresetKey>("all");
const dateFrom = ref("");
const dateTo = ref("");
const appliedRange = ref<Pick<LedgerQuery, "date_from" | "date_to">>({});
const kind = ref<LedgerKind>("all");
const page = ref(1);
const pageSize = 20;
const filterMsg = ref("");
const exporting = ref(false);

const totalPages = computed(() => Math.max(1, Math.ceil((ledger.value?.total ?? 0) / pageSize)));
const exportCapped = computed(() => (ledger.value?.total ?? 0) > 5000);

function isoDay(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function presetRange(p: Exclude<PresetKey, "custom">): Pick<LedgerQuery, "date_from" | "date_to"> {
  const now = new Date();
  if (p === "all") return {};
  if (p === "today") return { date_from: isoDay(now), date_to: isoDay(now) };
  if (p === "7d") {
    const from = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 6);
    return { date_from: isoDay(from), date_to: isoDay(now) };
  }
  return { date_from: isoDay(new Date(now.getFullYear(), now.getMonth(), 1)), date_to: isoDay(now) };
}

function applyPreset(p: Exclude<PresetKey, "custom">) {
  preset.value = p;
  const range = presetRange(p);
  dateFrom.value = range.date_from ?? "";
  dateTo.value = range.date_to ?? "";
  appliedRange.value = range;
  page.value = 1;
  filterMsg.value = "";
  void reload();
}

function isValidDayText(v: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(v)) return false;
  const [y, m, d] = v.split("-").map(Number);
  const dt = new Date(y, m - 1, d);
  return dt.getFullYear() === y && dt.getMonth() === m - 1 && dt.getDate() === d;
}

function applyCustomRange() {
  const from = dateFrom.value.trim();
  const to = dateTo.value.trim();
  if (!from && !to) return applyPreset("all");
  if ((from && !isValidDayText(from)) || (to && !isValidDayText(to))) {
    filterMsg.value = "日期格式须为 YYYY-MM-DD（如 2026-12-01）";
    return;
  }
  if (from && to && from > to) {
    filterMsg.value = "开始日期不能晚于结束日期";
    return;
  }
  preset.value = "custom";
  appliedRange.value = {
    date_from: from || undefined,
    date_to: to || undefined,
  };
  page.value = 1;
  filterMsg.value = "";
  void reload();
}

function setKind(k: LedgerKind) {
  if (kind.value === k) return;
  kind.value = k;
  page.value = 1;
  void reload();
}

function goPage(delta: number) {
  if (loading.value) return;
  const next = Math.min(totalPages.value, Math.max(1, page.value + delta));
  if (next === page.value) return;
  page.value = next;
  void reload();
}

async function onExport() {
  if (exporting.value) return;
  exporting.value = true;
  filterMsg.value = "";
  try {
    const blob = await exportLedgerCsv({ ...appliedRange.value, kind: kind.value });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `ledger_${isoDay(new Date())}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    if (exportCapped.value) filterMsg.value = "已导出最近 5000 条，更早记录请缩小日期范围";
  } catch {
    filterMsg.value = "导出失败，请重试";
  } finally {
    exporting.value = false;
  }
}

const fmtMoney = (v: string | number) =>
  Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

function fmtTime(iso: string): string {
  const d = new Date(iso);
  const hm = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  const startOf = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const dayDiff = Math.round((startOf(new Date()) - startOf(d)) / 86400000);
  if (dayDiff === 0) return `今天 ${hm}`;
  if (dayDiff === 1) return `昨天 ${hm}`;
  return `${d.getMonth() + 1}月${d.getDate()}日 ${hm}`;
}

const methodText = (m: string) => (m === "cash" ? "现金" : "微信转账");
const ledgerNum = (v?: string) => `¥ ${fmtMoney(v ?? "0.00")}`;

// 周图几何（原型：基线 150、顶 20、柱宽 6、双柱组）
const chart = computed(() => {
  const week = ledger.value?.week ?? [];
  const max = Math.max(1, ...week.flatMap((w) => [Number(w.expense), Number(w.income)]));
  const base = 150;
  const scale = (v: number) => (v / max) * (base - 20);
  const width = 46 + week.length * 84 + 6;
  return { week, base, scale, width };
});

// 0.15.0 修复轮（三镜 high）：未确认入账暂存 sessionStorage——
// 提交后响应丢失（关窗/刷新/再开一单）时，重开弹窗恢复原键原单，杜绝同笔卖货换键双记；
// 成功或取消时清除
const PENDING_SALE_KEY = "ledger-pending-sale";
type PendingSale = { key: string; payload: Parameters<typeof createSale>[0] };

function readPendingSale(): PendingSale | null {
  try {
    const raw = sessionStorage.getItem(PENDING_SALE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as PendingSale;
    return typeof parsed?.key === "string" && parsed?.payload ? parsed : null;
  } catch {
    return null;
  }
}

function openSale() {
  saleAmount.value = "";
  saleMemo.value = "";
  saleMethod.value = "wechat_transfer";
  saleMsg.value = "";
  saleCategoryId.value = null;
  saleWeight.value = "";
  saleQuantity.value = "";
  saleCatOpen.value = false;
  saleCatIndex.value = 0;
  const pending = readPendingSale();
  if (pending) {
    // 上一笔结果未明：恢复原键原单，站长可原样重试（同键重放）或取消（DeskView 结算台同款语义）
    saleIdemKey.value = pending.key;
    saleAmount.value = pending.payload.amount;
    saleMemo.value = pending.payload.memo;
    saleMethod.value = pending.payload.method;
    saleCategoryId.value = pending.payload.category_id ?? null;
    saleWeight.value = pending.payload.weight ?? "";
    saleQuantity.value = pending.payload.quantity != null ? String(pending.payload.quantity) : "";
    saleMsg.value = "上一笔入账结果未确认，已恢复原样：请原样重试，或取消后再记一笔";
  } else {
    // 弹窗打开即生成幂等键——网络重试/双击重提同一笔卖货时服务端重放原回执，
    // 不重复 Sale+出库双写；键随弹窗生命周期重置
    saleIdemKey.value = newSaleKey();
  }
  saleOpen.value = true;
  if (saleCategories.value === null || saleCatError.value) {
    fetchCategoryList()
      .then((list) => {
        saleCategories.value = list.items;
        saleCatError.value = false;
      })
      .catch(() => {
        saleCatError.value = true; // 保持 null，下次打开弹窗自动重试（不静默降级为空列表）
      });
  }
}

function cancelSale() {
  sessionStorage.removeItem(PENDING_SALE_KEY);
  saleOpen.value = false;
}

const leafCategories = computed(() => (saleCategories.value ?? []).filter((c) => c.parent_id !== null));
const saleCategory = computed(() => leafCategories.value.find((c) => c.id === saleCategoryId.value) ?? null);
const saleIsWeight = computed(() => saleCategory.value?.pricing_type === "weight");
// 0.15.0：卖货幂等键（crypto.randomUUID 优先，旧内核降级 16 位随机 hex）
const saleIdemKey = ref("");
function newSaleKey(): string {
  const c = globalThis.crypto as Crypto | undefined;
  if (c && typeof c.randomUUID === "function") return c.randomUUID();
  return `sale-${Array.from({ length: 16 }, () => Math.floor(Math.random() * 16).toString(16)).join("")}`;
}

async function submitSale() {
  if (saving.value) return;
  saleMsg.value = "";
  const amount = Number(String(saleAmount.value).trim());
  if (!Number.isFinite(amount) || amount <= 0) {
    saleMsg.value = "请填写金额";
    return;
  }
  if (!/^\d+(\.\d{1,2})?$/.test(String(saleAmount.value).trim())) {
    saleMsg.value = "金额最多两位小数";
    return;
  }
  if (!saleMemo.value.trim()) {
    saleMsg.value = "请填写摘要";
    return;
  }
  const payload: Parameters<typeof createSale>[0] = {
    amount: amount.toFixed(2),
    memo: saleMemo.value.trim(),
    method: saleMethod.value,
  };
  if (saleCategory.value) {
    const qtyText = saleIsWeight.value ? String(saleWeight.value).trim() : String(saleQuantity.value).trim();
    if (saleIsWeight.value) {
      if (!/^\d+(\.\d{1,2})?$/.test(qtyText) || Number(qtyText) <= 0) {
        saleMsg.value = "请填写出库称重（最多两位小数）";
        return;
      }
      payload.category_id = saleCategory.value.id;
      payload.weight = qtyText;
    } else {
      if (!/^\d+$/.test(qtyText) || Number(qtyText) <= 0) {
        saleMsg.value = "请填写出库数量（整数）";
        return;
      }
      payload.category_id = saleCategory.value.id;
      payload.quantity = Number(qtyText);
    }
  }
  payload.idempotency_key = saleIdemKey.value; // 0.15.0：提交期间重试复用同一键
  // 修复轮：结果未明保护——先把键与请求体暂存，成功才清除
  sessionStorage.setItem(PENDING_SALE_KEY, JSON.stringify({ key: saleIdemKey.value, payload }));
  saving.value = true;
  try {
    const receipt = await createSale(payload);
    sessionStorage.removeItem(PENDING_SALE_KEY);
    saleOpen.value = false;
    // 修复轮（三镜 high）：入账提示必须按服务端回执构建——原样用表单值会在
    // 「响应丢失后改单重试」场景下把 ¥100 回执报成 ¥120 已入账
    paidNotice.value = `已入账 ¥ ${fmtMoney(Number(receipt.amount))}（${methodText(receipt.method)}）`;
    errorMsg.value = "";
    page.value = 1;
    await reload();
    if (errorMsg.value) {
      errorMsg.value = "刷新失败，入账已生效，请刷新页面查看最新流水";
    }
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
    saleMsg.value = typeof detail === "string" ? detail : "入账失败，请重试";
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <div class="ledger-page">
    <div class="module-head">
      <span class="module-title">流水账</span>
      <span class="head-right">
        <button class="export-btn" :disabled="exporting" @click="onExport">
          {{ exporting ? "导出中…" : exportCapped ? "导出最近 5000 条" : "导出 CSV" }}
        </button>
        <button class="sale-open-btn" @click="openSale">记一笔卖货</button>
        <span class="module-note">{{ dateNote }}</span>
      </span>
    </div>

    <div v-if="errorMsg" class="error-line">{{ errorMsg }}</div>
    <div v-if="paidNotice" class="paid-notice">{{ paidNotice }}</div>

    <template v-if="ledger">
      <!-- 汇总三格 -->
      <div class="sum-row">
        <div class="sum-cell sum-cell-first">
          <div class="sum-label">今日收货支出</div>
          <div class="sum-num">¥ {{ fmtMoney(ledger.today_expense) }}</div>
        </div>
        <div class="sum-cell">
          <div class="sum-label">今日卖货收入</div>
          <div class="sum-num sum-num-green">¥ {{ fmtMoney(ledger.today_income) }}</div>
        </div>
        <div class="sum-cell">
          <div class="sum-label">本月净额</div>
          <div class="sum-num">¥ {{ fmtMoney(ledger.month_net) }}</div>
        </div>
      </div>

      <!-- 赊账/现金口径汇总（0.25.0） -->
      <div class="cash-sum-bar">
        <div class="cash-sum-cell">
          <div class="cash-sum-label">本月卖货收入</div>
          <div class="cash-sum-val">{{ ledgerNum(ledger.month_income ?? ledger.month_net) }}</div>
        </div>
        <div class="cash-sum-cell">
          <div class="cash-sum-label">收购已付（现金+微信）</div>
          <div class="cash-sum-val">{{ ledgerNum(ledger.month_paid) }}</div>
        </div>
        <div class="cash-sum-cell">
          <div class="cash-sum-label">本月赊账挂账</div>
          <div class="cash-sum-val ochre">{{ ledgerNum(ledger.month_credit) }}</div>
          <div class="cash-sum-note">挂账成本已记支出，未付现金</div>
        </div>
        <div class="cash-sum-cell">
          <div class="cash-sum-label">本月还款销账</div>
          <div class="cash-sum-val pine">{{ ledgerNum(ledger.month_repay) }}</div>
        </div>
        <div class="cash-sum-cell">
          <div class="cash-sum-label">现金净结余</div>
          <div class="cash-sum-val pine">{{ ledgerNum(ledger.month_cash_net) }}</div>
        </div>
      </div>

      <!-- 筛选栏：预设区间 + 自定义日期文本 + 收支类型 -->
      <div class="filter-bar">
        <div class="seg-group" role="group" aria-label="快捷日期">
          <button
            v-for="p in ([['today', '今天'], ['7d', '近7天'], ['month', '本月'], ['all', '全部']] as const)"
            :key="p[0]"
            type="button"
            class="seg-btn"
            :class="{ 'seg-btn-on': preset === p[0] }"
            @click="applyPreset(p[0])"
          >{{ p[1] }}</button>
        </div>
        <div class="date-inputs">
          <input v-model="dateFrom" class="date-input" type="text" placeholder="开始 YYYY-MM-DD" aria-label="开始日期" @keyup.enter="applyCustomRange" />
          <span class="date-sep">—</span>
          <input v-model="dateTo" class="date-input" type="text" placeholder="结束 YYYY-MM-DD" aria-label="结束日期" @keyup.enter="applyCustomRange" />
          <button type="button" class="filter-apply" @click="applyCustomRange">查询</button>
        </div>
        <div class="seg-group type-seg-group" role="group" aria-label="流水类型">
          <button
            v-for="k in ([['all', '全部'], ['expense', '收货支出'], ['income', '卖货收入'], ['credit', '赊账挂账'], ['repay', '还款销账']] as const)"
            :key="k[0]"
            type="button"
            class="seg-btn"
            :class="{ 'seg-btn-on': kind === k[0] }"
            @click="setKind(k[0])"
          >{{ k[1] }}</button>
        </div>
      </div>
      <div v-if="filterMsg" class="filter-msg">{{ filterMsg }}</div>

      <!-- 流水表 -->
      <div class="tr-head">
        <span class="c-time">时间</span>
        <span class="c-type">类型</span>
        <span class="c-memo">摘要</span>
        <span class="c-amt c-amt-head">金额</span>
        <span class="c-method">结算方式</span>
      </div>
      <div v-if="ledger.rows.length === 0" class="tr-empty">○ 暂时没有流水</div>
      <div v-for="(r, i) in ledger.rows" :key="i" class="tr">
        <span class="c-time">{{ fmtTime(r.created_at) }}</span>
        <span class="c-type">{{ r.kind === "income" ? "卖货收入" : r.kind === "repay" ? "还款销账" : "收货付款" }}</span>
        <span class="c-memo">{{ r.memo }}</span>
        <span class="c-amt" :class="{ 'c-amt-in': r.kind === 'income' || r.kind === 'repay', 'c-amt-credit': r.method === 'credit' }">
          {{ r.kind === "income" || r.kind === "repay" ? "+" : "-" }}¥ {{ fmtMoney(r.amount) }}
        </span>
        <span class="c-method">
          <span v-if="r.kind === 'expense' && r.method === 'credit'" class="credit-badge">赊账未付</span>
          <template v-else-if="r.kind === 'repay'">{{ r.method === 'cash' ? '现金还款' : '微信还款' }}</template>
          <template v-else>{{ methodText(r.method) }}</template>
        </span>
      </div>
      <div class="pager">
        <span class="pager-total">共 {{ ledger.total }} 条</span>
        <button type="button" class="pager-btn" :disabled="loading || page <= 1" @click="goPage(-1)">上一页</button>
        <span class="pager-info">第 {{ page }} / {{ totalPages }} 页</span>
        <button type="button" class="pager-btn" :disabled="loading || page >= totalPages" @click="goPage(1)">下一页</button>
      </div>

      <p class="ledger-caliber-note">
        口径说明：赊账发生记「赊账未付」挂账支出；还款属清偿旧债，单列「还款销账」不重复计入收购支出；现金净结余 = 卖货收入 − 收购已付（现金+微信）+ 本月已收还款。
      </p>

      <!-- 本周收支 -->
      <div class="chart-head">本周收支</div>
      <div class="legend">
        <span class="legend-item"><span class="legend-swatch swatch-exp"></span>收货支出</span>
        <span class="legend-item"><span class="legend-swatch swatch-inc"></span>卖货收入</span>
      </div>
      <svg :width="chart.width" height="190" :viewBox="`0 0 ${chart.width} 190`" class="week-chart">
        <g
          v-for="(w, i) in chart.week"
          :key="w.label"
          class="bar-group"
          :style="{ animationDelay: i * 70 + 'ms' }"
        >
          <rect
            :x="46 + i * 84"
            :y="chart.base - chart.scale(Number(w.expense))"
            width="6"
            :height="chart.scale(Number(w.expense))"
            fill="#1A1A18"
          />
          <rect
            :x="46 + i * 84 + 10"
            :y="chart.base - chart.scale(Number(w.income))"
            width="6"
            :height="chart.scale(Number(w.income))"
            fill="#2F5D3A"
          />
          <text :x="46 + i * 84 + 14" y="172" text-anchor="middle" font-size="12" fill="#55534C">
            {{ w.label }}
          </text>
        </g>
        <line x1="30" :y1="chart.base" :x2="chart.width - 20" :y2="chart.base" stroke="rgba(26,26,24,0.35)" stroke-width="1" />
      </svg>
    </template>

    <!-- 卖货登记弹窗（复用价目页 overlay 模式） -->
    <div v-if="saleOpen" class="overlay" @click.self="saleOpen = false">
      <div class="modal">
        <div class="modal-title">记一笔卖货</div>
        <div class="field-label">金额 ¥</div>
        <input v-model="saleAmount" class="sale-amount-input" type="text" inputmode="decimal" placeholder="0.00" :disabled="saving" />
        <div class="field-label">出库品类（可选）</div>
        <div v-if="saleCatError" class="modal-msg">品类列表加载失败，重新打开本弹窗将自动重试；不挂品类可只记收入</div>
        <div class="sale-cat-wrap" @focusout="onCatWrapFocusout">
          <button
            ref="saleCatBtn"
            type="button"
            class="sale-cat-btn"
            :disabled="saving"
            :aria-expanded="saleCatOpen"
            @click="saleCatOpen ? (saleCatOpen = false) : openCatMenu()"
            @keydown="onCatBtnKeydown"
          >
            <span>{{ saleCategory?.name ?? "不关联品类（只记收入）" }}</span>
            <svg width="10" height="6" viewBox="0 0 10 6" aria-hidden="true">
              <path d="M1 1 L5 5 L9 1" fill="none" stroke="currentColor" stroke-width="1.2" />
            </svg>
          </button>
          <div v-if="saleCatOpen" ref="saleCatMenu" class="sale-cat-menu" role="listbox" @keydown="onCatOptionKeydown">
            <button
              v-for="(opt, i) in catOptions"
              :key="opt.id ?? -1"
              type="button"
              role="option"
              :aria-selected="saleCategoryId === opt.id"
              :class="['sale-cat-opt', { 'sale-cat-opt-on': saleCategoryId === opt.id, 'sale-cat-opt-active': saleCatIndex === i }]"
              @click="chooseCat(opt.id)"
            >
              {{ opt.name }}
            </button>
          </div>
        </div>
        <template v-if="saleCategory">
          <div class="field-label">{{ saleIsWeight ? "出库称重 kg" : "出库数量 台" }}</div>
          <input
            v-if="saleIsWeight"
            :disabled="saving"
            v-model="saleWeight"
            class="sale-qty-input"
            type="text"
            inputmode="decimal"
            placeholder="0.00"
          />
          <input
            v-else
            :disabled="saving"
            v-model="saleQuantity"
            class="sale-qty-input"
            type="text"
            inputmode="numeric"
            placeholder="0"
          />
          <div class="sale-hint">将同时记一笔出库流水并扣减库存结余</div>
        </template>
        <div class="field-label">摘要</div>
        <input v-model="saleMemo" class="sale-memo-input" type="text" placeholder="卖给下游打包站（黄板纸 1.2 吨）" :disabled="saving" />
        <div class="field-label">结算方式</div>
        <div class="radio-row">
          <label class="radio-item" :class="{ 'radio-disabled': saving }" @click="!saving && (saleMethod = 'wechat_transfer')">
            <span class="radio-dot" :class="{ 'radio-dot-on': saleMethod === 'wechat_transfer' }">
              <span v-if="saleMethod === 'wechat_transfer'" class="radio-inner"></span>
            </span>
            微信转账
          </label>
          <label class="radio-item" :class="{ 'radio-disabled': saving }" @click="!saving && (saleMethod = 'cash')">
            <span class="radio-dot" :class="{ 'radio-dot-on': saleMethod === 'cash' }">
              <span v-if="saleMethod === 'cash'" class="radio-inner"></span>
            </span>
            现金
          </label>
        </div>
        <div v-if="saleMsg" class="modal-msg">{{ saleMsg }}</div>
        <div class="modal-btns">
          <button class="modal-btn btn-solid" :disabled="saving" @click="submitSale">
            {{ saving ? "入账中…" : saleCategory ? "入账并出库" : "确认入账" }}
          </button>
          <button class="modal-btn btn-line" :disabled="saving" @click="cancelSale">取消</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 与原型 dir-1-admin ledgerStyles 一致 */
.ledger-page {
  background: #fafaf7;
  min-height: 100%;
  padding: 28px 32px 32px;
  color: #1a1a18;
}

.module-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding-bottom: 16px;
  border-bottom: 1px solid #1a1a18;
}

.module-title {
  font-size: 18px;
  letter-spacing: 0.1em;
}

.head-right {
  display: flex;
  align-items: center;
  gap: 18px;
}

.module-note {
  font-size: 14px;
  color: #55534c;
  letter-spacing: 0.05em;
}

.sale-open-btn {
  height: 44px;
  padding: 0 18px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid #1a1a18;
  color: #1a1a18;
  font-size: 14px;
  letter-spacing: 0.1em;
  background: transparent;
  border-radius: 3px;
  cursor: pointer;
  font-family: inherit;
}

.error-line {
  margin-top: 14px;
  font-size: 14px;
  color: #8a3b2e;
}

.sum-row {
  display: flex;
  margin-top: 24px;
  border-top: 1px solid #1a1a18;
  border-bottom: 1px solid rgba(26, 26, 24, 0.16);
}

.sum-cell {
  flex: 1;
  padding: 18px 24px 20px;
  border-left: 1px solid rgba(26, 26, 24, 0.16);
}

.sum-cell-first {
  flex: 1;
  padding: 18px 24px 20px;
}

.sum-label {
  font-size: 12px;
  color: #55534c;
  letter-spacing: 0.2em;
}

.sum-num {
  font-family: "Noto Serif SC", serif;
  font-size: 34px;
  font-weight: 600;
  margin-top: 8px;
  font-variant-numeric: tabular-nums;
}

.sum-num-green {
  color: #2f5d3a;
}

.export-btn {
  height: 44px;
  padding: 0 18px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--hairline, rgba(26, 26, 24, 0.16));
  color: var(--ink-soft, #55534c);
  font-size: 14px;
  letter-spacing: 0.08em;
  background: transparent;
  border-radius: var(--radius-control, 3px);
  cursor: pointer;
  font-family: inherit;
}

.export-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.export-btn:focus-visible,
.seg-btn:focus-visible,
.date-input:focus-visible,
.filter-apply:focus-visible,
.pager-btn:focus-visible {
  outline: 2px solid var(--pine, #2f5d3a);
  outline-offset: 2px;
}

.filter-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 20px;
}

.seg-group {
  display: inline-flex;
  border: 1px solid var(--hairline, rgba(26, 26, 24, 0.16));
  border-radius: var(--radius-control, 3px);
  overflow: hidden;
}

.seg-btn {
  border: none;
  border-right: 1px solid var(--hairline, rgba(26, 26, 24, 0.16));
  background: transparent;
  color: var(--ink-soft, #55534c);
  font-size: 13px;
  padding: 7px 12px;
  cursor: pointer;
  font-family: inherit;
}

.seg-btn:last-child {
  border-right: none;
}

.seg-btn-on {
  background: var(--pine, #2f5d3a);
  color: var(--paper, #fafaf7);
}

.date-inputs {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.date-input {
  width: 136px;
  border: none;
  border-bottom: 1px solid var(--hairline, rgba(26, 26, 24, 0.16));
  background: transparent;
  color: var(--ink, #1a1a18);
  font-size: 13px;
  font-family: inherit;
  padding: 7px 2px;
}

.date-sep {
  color: var(--ink-soft, #55534c);
}

.filter-apply,
.pager-btn {
  border: 1px solid var(--hairline, rgba(26, 26, 24, 0.16));
  background: transparent;
  color: var(--ink, #1a1a18);
  font-size: 13px;
  padding: 6px 12px;
  border-radius: var(--radius-control, 3px);
  cursor: pointer;
  font-family: inherit;
}

.pager-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.filter-msg {
  margin-top: 8px;
  font-size: 13px;
  color: var(--error, #8a3b2e);
}

.pager {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 12px;
  padding-top: 12px;
  font-size: 13px;
  color: var(--ink-soft, #55534c);
}

.pager-total {
  margin-right: auto;
  font-variant-numeric: tabular-nums;
}

@media (max-width: 640px) {
  .date-input {
    width: 112px;
  }
  .filter-bar {
    gap: 10px;
  }
}

.tr-head {
  display: flex;
  align-items: baseline;
  padding: 0 0 10px;
  margin-top: 30px;
  border-bottom: 1px solid #1a1a18;
  font-size: 12px;
  color: #55534c;
  letter-spacing: 0.15em;
}

.tr {
  display: flex;
  align-items: center;
  min-height: 48px;
  border-bottom: 1px solid rgba(26, 26, 24, 0.1);
  font-size: 14px;
}

.tr-empty {
  padding: 22px 0;
  font-size: 14px;
  color: #55534c;
  border-bottom: 1px solid rgba(26, 26, 24, 0.1);
}

.c-time {
  width: 110px;
  flex-shrink: 0;
  color: #55534c;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.c-type {
  width: 96px;
  flex-shrink: 0;
}

.c-memo {
  flex: 1;
  min-width: 0;
}

.c-amt {
  width: 130px;
  flex-shrink: 0;
  text-align: right;
  font-family: "Noto Serif SC", serif;
  font-weight: 600;
  font-size: 15px;
  font-variant-numeric: tabular-nums;
}

.c-amt-head {
  font-family: inherit;
  font-weight: 400;
  font-size: 12px;
}

.c-amt-in {
  color: #2f5d3a;
}

.c-method {
  width: 90px;
  flex-shrink: 0;
  text-align: right;
  color: #55534c;
  font-size: 12px;
}

.chart-head {
  font-size: 12px;
  color: #55534c;
  letter-spacing: 0.25em;
  margin-top: 36px;
  padding-bottom: 10px;
  border-bottom: 1px solid #1a1a18;
}

.legend {
  display: flex;
  gap: 22px;
  margin-top: 14px;
  font-size: 12px;
  color: #55534c;
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 8px;
}

.legend-swatch {
  width: 10px;
  height: 10px;
}

.swatch-exp {
  background: #1a1a18;
}

.swatch-inc {
  background: #2f5d3a;
}

.week-chart {
  display: block;
  margin-top: 8px;
}

/* 入场生长：柱组首次渲染即播（CSS animation，不依赖接口返回时序） */
.bar-group {
  transform-box: fill-box;
  transform-origin: bottom;
  animation: bar-grow 520ms ease-out both;
}

@keyframes bar-grow {
  from {
    transform: scaleY(0);
  }
  to {
    transform: scaleY(1);
  }
}

.paid-notice {
  margin-top: 14px;
  font-size: 14px;
  color: #2f5d3a;
}

/* 弹窗（复用价目页模式） */
.overlay {
  position: fixed;
  inset: 0;
  background: rgba(26, 26, 24, 0.32);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 20;
}

.modal {
  width: 380px;
  background: #fafaf7;
  border: 1px solid #1a1a18;
  padding: 24px 28px 26px;
}

.modal-title {
  font-size: 16px;
  letter-spacing: 0.1em;
  padding-bottom: 14px;
  border-bottom: 1px solid #1a1a18;
}

.field-label {
  font-size: 12px;
  color: #55534c;
  letter-spacing: 0.2em;
  margin-top: 18px;
}

.sale-amount-input {
  width: 100%;
  margin-top: 8px;
  border: none;
  border-bottom: 1px solid #1a1a18;
  background: transparent;
  font-family: "Noto Serif SC", serif;
  font-size: 28px;
  color: #1a1a18;
  padding: 4px 0;
  outline: none;
  font-variant-numeric: tabular-nums;
}

.sale-memo-input {
  width: 100%;
  margin-top: 8px;
  border: none;
  border-bottom: 1px solid rgba(26, 26, 24, 0.16);
  background: transparent;
  font-size: 14px;
  color: #1a1a18;
  padding: 8px 0;
  outline: none;
  font-family: inherit;
}

.sale-cat-wrap {
  position: relative;
  margin-top: 8px;
}

.sale-cat-btn {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  border: none;
  border-bottom: 1px solid rgba(26, 26, 24, 0.16);
  background: transparent;
  font-size: 14px;
  color: #1a1a18;
  padding: 8px 0;
  cursor: pointer;
  font-family: inherit;
  text-align: left;
}

.sale-cat-btn:focus-visible,
.sale-cat-opt:focus-visible {
  outline: 2px solid #2f5d3a;
  outline-offset: 2px;
}

.sale-cat-menu {
  position: absolute;
  top: 100%;
  left: 0;
  right: 0;
  z-index: 5;
  background: #fafaf7;
  border: 1px solid #1a1a18;
  max-height: 220px;
  overflow-y: auto;
}

.sale-cat-opt {
  display: block;
  width: 100%;
  border: none;
  border-bottom: 1px solid rgba(26, 26, 24, 0.1);
  background: transparent;
  font-size: 14px;
  color: #1a1a18;
  padding: 10px 12px;
  cursor: pointer;
  font-family: inherit;
  text-align: left;
}

.sale-cat-opt:last-child {
  border-bottom: none;
}

.sale-cat-opt-active {
  background: rgba(47, 93, 58, 0.08);
}

.sale-cat-opt-on {
  color: #2f5d3a;
}

.sale-qty-input {
  width: 100%;
  margin-top: 8px;
  border: none;
  border-bottom: 1px solid rgba(26, 26, 24, 0.16);
  background: transparent;
  font-family: "Noto Serif SC", serif;
  font-size: 20px;
  color: #1a1a18;
  padding: 4px 0;
  outline: none;
  font-variant-numeric: tabular-nums;
}

.sale-hint {
  margin-top: 6px;
  font-size: 12px;
  color: #55534c;
}

.radio-row {
  display: flex;
  gap: 20px;
  margin-top: 8px;
}

.radio-disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.radio-item {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  font-size: 14px;
  cursor: pointer;
}

.radio-dot {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  border: 1px solid #1a1a18;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.radio-dot-on {
  border: 1px solid #2f5d3a;
}

.radio-inner {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #2f5d3a;
}

.modal-msg {
  margin-top: 14px;
  font-size: 14px;
  color: #8a3b2e;
}

.modal-btns {
  display: flex;
  gap: 12px;
  margin-top: 22px;
}

.modal-btn {
  height: 48px;
  padding: 0 24px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 14px;
  letter-spacing: 0.2em;
  border-radius: 3px;
  cursor: pointer;
  font-family: inherit;
}

.btn-solid {
  background: #2f5d3a;
  color: #fafaf7;
  border: none;
}

.btn-line {
  background: transparent;
  border: 1px solid #1a1a18;
  color: #1a1a18;
}
@media (max-width: 768px) {
  .ledger-page {
    padding: 20px 16px 28px;
  }
  .module-head {
    flex-wrap: wrap;
    row-gap: 10px;
  }
  .head-right {
    flex-wrap: wrap;
    gap: 10px;
  }
  .sum-row {
    flex-wrap: wrap;
  }
  .sum-cell,
  .sum-cell-first {
    flex: 1 1 100%;
    padding: 14px 12px;
    border-left: none;
    border-top: 1px solid rgba(26, 26, 24, 0.12);
  }
  .sum-cell-first {
    border-top: none;
  }
  .sum-num {
    font-size: 24px;
  }
  .date-inputs {
    max-width: 100%;
  }
  .tr-head {
    letter-spacing: 0;
    font-size: 12px;
  }
  .tr {
    align-items: flex-start;
    padding: 10px 0;
  }
  .c-time,
  .c-type,
  .c-amt,
  .c-method {
    box-sizing: border-box;
    padding-right: 6px;
  }
  .c-time {
    width: 76px;
    font-size: 12px;
    line-height: 1.35;
  }
  .c-type {
    width: 60px;
    font-size: 12px;
    line-height: 1.35;
  }
  .c-memo {
    font-size: 13px;
    overflow-wrap: anywhere;
    line-height: 1.35;
  }
  .c-amt {
    width: 90px;
    font-size: 14px;
  }
  .c-method {
    width: 62px;
    font-size: 12px;
    line-height: 1.35;
  }
  .pager {
    flex-wrap: wrap;
    gap: 8px;
  }
  .modal {
    width: min(380px, calc(100vw - 32px));
    box-sizing: border-box;
  }
}

.cash-sum-bar { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 0; margin-top: 14px; border: 1px solid var(--hairline); border-radius: var(--r-sm); background: #fff; }
.cash-sum-cell { padding: 12px 14px; border-left: 1px solid var(--hairline-soft); min-width: 0; }
.cash-sum-cell:first-child { border-left: none; }
.cash-sum-label { font-size: 12px; color: var(--ink-soft); }
.cash-sum-val { font-family: var(--serif); font-size: 20px; font-weight: 700; margin-top: 6px; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.cash-sum-val.ochre { color: var(--ochre); }
.cash-sum-val.pine { color: var(--pine); }
.cash-sum-note { font-size: 12px; color: var(--ink-3); margin-top: 2px; line-height: 1.4; }
.type-seg-group { flex-wrap: wrap; }
.credit-badge { display: inline-block; background: var(--ochre-bg); color: var(--ochre); border-radius: 4px; padding: 2px 4px; font-size: 12px; font-weight: 600; line-height: 1.2; }
.c-amt-credit { color: var(--ochre); }
.ledger-caliber-note { margin: 14px 0 4px; font-size: 12px; color: var(--ink-soft); line-height: 1.6; }
@media (max-width: 900px) {
  .cash-sum-bar { grid-template-columns: repeat(2, 1fr); }
  .cash-sum-cell:nth-child(3) { border-left: none; }
}
@media (max-width: 768px) {
  .cash-sum-bar { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .cash-sum-cell { padding: 10px 10px; }
  .cash-sum-val { font-size: 16px; }
  .credit-badge { font-size: 12px; padding: 2px 4px; }
}
</style>
