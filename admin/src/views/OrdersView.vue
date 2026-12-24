<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  acceptOrder,
  cancelOrder,
  exportOrdersCsv,
  fetchAdminOrders,
  fetchBoard,
  type Board,
  type BoardOrder,
  type HistoryResult,
} from "../api/orders";
import { voidSettlement } from "../api/settlements";
import ReslotModal from "../components/ReslotModal.vue";
import VoidPanel from "../components/VoidPanel.vue";
import UiIcon from "../components/UiIcon.vue";
import { fmt2, fmtPhone, methodLabel, orderTypeLabel } from "../utils/format";
import { isValidIsoDate, overdueInfo, slotLabel } from "../utils/order-time";
import { useIsMobile } from "../utils/useMedia";

const router = useRouter();
const route = useRoute();
const isMobile = useIsMobile(768);

const viewMode = ref<"board" | "history">(route?.query?.view === "history" ? "history" : "board");
const board = ref<Board | null>(null);
const busy = ref(false);
const errorMsg = ref("");
const noticeMsg = ref("");
const cancellingOrder = ref<BoardOrder | null>(null);
const reslotOrder = ref<BoardOrder | null>(null);
const orderSearch = ref("");

const now = new Date();
const WEEKDAYS = ["日", "一", "二", "三", "四", "五", "六"];
const dateNote = `${now.getMonth() + 1}月${now.getDate()}日 星期${WEEKDAYS[now.getDay()]}`;

let noticeTimer: ReturnType<typeof setTimeout> | null = null;
function showNotice(text: string) {
  noticeMsg.value = text;
  if (noticeTimer) clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => {
    noticeMsg.value = "";
  }, 2400);
}

function fallbackCopy(text: string): boolean {
  if (typeof document === "undefined" || typeof document.execCommand !== "function") return false;
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.style.position = "fixed";
  ta.style.left = "-9999px";
  document.body.appendChild(ta);
  ta.select();
  try {
    return Boolean(document.execCommand("copy"));
  } catch {
    return false;
  } finally {
    document.body.removeChild(ta);
  }
}

async function copyPhone(o: BoardOrder) {
  if (!o.contact_phone) return;
  let copied = false;
  try {
    if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(o.contact_phone);
      copied = true;
    }
  } catch {
    copied = false;
  }
  if (!copied) copied = fallbackCopy(o.contact_phone);
  if (copied) {
    showNotice(`已复制手机号 ${fmtPhone(o.contact_phone)}`);
  } else {
    showNotice(`手机号：${fmtPhone(o.contact_phone)}（请长按或选中复制）`);
  }
}

async function copyOrderNo(o: BoardOrder) {
  let copied = false;
  try {
    if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(o.order_no);
      copied = true;
    }
  } catch {
    copied = false;
  }
  if (!copied) copied = fallbackCopy(o.order_no);
  showNotice(copied ? `已复制单号 ${o.order_no}` : `单号：${o.order_no}（请长按或选中复制）`);
}

function matchesSearch(o: BoardOrder): boolean {
  const q = orderSearch.value.trim().toLowerCase();
  if (!q) return true;
  return (
    o.order_no.toLowerCase().includes(q) ||
    (o.contact_phone || "").includes(q) ||
    (o.contact_name || "").includes(q) ||
    (o.summary || "").toLowerCase().includes(q)
  );
}

function sortLive(list: BoardOrder[]): BoardOrder[] {
  return [...list].sort((a, b) => {
    const oa = overdueInfo(a);
    const ob = overdueInfo(b);
    if (oa && !ob) return -1;
    if (!oa && ob) return 1;
    if (oa && ob && oa.endMs !== ob.endMs) return oa.endMs - ob.endMs;
    return (a.created_at || "").localeCompare(b.created_at || "") || a.id - b.id;
  });
}

const cols = computed(() => {
  const p = (board.value?.pending ?? []).filter(matchesSearch);
  const a = (board.value?.accepted ?? []).filter(matchesSearch);
  const d = (board.value?.done_today ?? []).filter(matchesSearch);
  return [
    { key: "pending", title: "待接单", badgeCls: "u-badge-solid", list: sortLive(p) },
    { key: "accepted", title: "已接单　进行中", badgeCls: "u-badge-pine", list: sortLive(a) },
    { key: "done", title: "今日已完成", badgeCls: "u-badge-gray", list: d },
  ];
});

async function reload() {
  board.value = await fetchBoard();
}

const voidTarget = ref<BoardOrder | null>(null);
const voiding = ref(false);
const voidError = ref("");

function openVoid(o: BoardOrder) {
  voidTarget.value = o;
  voidError.value = "";
}

async function onVoidSubmit(reason: string) {
  const target = voidTarget.value;
  if (!target?.settlement_id || voiding.value) return;
  voiding.value = true;
  voidError.value = "";
  try {
    const res = await voidSettlement(target.settlement_id, reason);
    voidTarget.value = null;
    showNotice(res.order_status === "accepted" ? "已红冲回账，订单已退回待称重" : "已红冲，库存与台账已回冲");
    await reload();
    if (viewMode.value === "history") await loadHistory(false);
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
    voidError.value = typeof detail === "string" ? detail : "红冲失败，请稍后重试";
  } finally {
    voiding.value = false;
  }
}

onMounted(() => {
  reload().catch(() => {
    errorMsg.value = "看板加载失败，请刷新重试";
  });
});

async function run(fn: () => Promise<void>) {
  if (busy.value) return;
  busy.value = true;
  errorMsg.value = "";
  try {
    await fn();
    await reload();
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
    errorMsg.value = typeof detail === "string" ? detail : "操作失败，请刷新重试";
  } finally {
    busy.value = false;
  }
}

const onAccept = (o: BoardOrder) => run(() => acceptOrder(o.id));
const askCancel = (o: BoardOrder) => {
  cancellingOrder.value = o;
};
const doCancel = () => {
  const target = cancellingOrder.value;
  cancellingOrder.value = null;
  if (target) void run(() => cancelOrder(target.id));
};
const onDone = (o: BoardOrder) => router.push({ path: "/desk", query: { order: String(o.id) } });
const openReslot = (o: BoardOrder) => {
  reslotOrder.value = o;
};
const onReslotSaved = () => {
  if (viewMode.value === "history") void loadHistory();
  showNotice("预约时间已更新");
};

function fmtClock(iso?: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

// ================= 历史订单 =================
const HIST_TABS = [
  { key: "all", label: "全部" },
  { key: "pending", label: "待接单" },
  { key: "accepted", label: "已接单" },
  { key: "done", label: "已完成" },
  { key: "cancelled", label: "已取消" },
];
const STATUS_TEXT: Record<string, string> = {
  pending: "待接单", accepted: "已接单", done: "已完成", cancelled: "已取消",
};
function statusBadgeCls(st: string): string {
  if (st === "done") return "u-badge-pine";
  if (st === "accepted") return "u-badge-pine";
  if (st === "pending") return "u-badge-ochre";
  return "u-badge-gray";
}

const historyStatus = ref("all");
const historyQ = ref("");
const dateFrom = ref("");
const dateTo = ref("");
const page = ref(1);
const PAGE_SIZE = 20;
const historyData = ref<HistoryResult | null>(null);
const historyLoading = ref(false);
const historyError = ref("");
const expandedId = ref<number | null>(null);
const exporting = ref(false);
let historyLoadedOnce = false;

const totalPages = computed(() =>
  Math.max(1, Math.ceil((historyData.value?.total ?? 0) / PAGE_SIZE)),
);

function currentHistoryFilters() {
  return {
    status: historyStatus.value,
    ...(historyQ.value.trim() ? { q: historyQ.value.trim() } : {}),
    ...(dateFrom.value.trim() ? { date_from: dateFrom.value.trim() } : {}),
    ...(dateTo.value.trim() ? { date_to: dateTo.value.trim() } : {}),
  };
}

// 日期输入掩码：连续 8 位数字自动格式化为 YYYY-MM-DD（已带 - 的输入按位重组，上限 10 字符）
function maskDateInput(v: string): string {
  const digits = v.replace(/[^\d]/g, "").slice(0, 8);
  if (digits.length <= 4) return digits;
  if (digits.length <= 6) return `${digits.slice(0, 4)}-${digits.slice(4)}`;
  return `${digits.slice(0, 4)}-${digits.slice(4, 6)}-${digits.slice(6)}`;
}

function validateHistoryDates(): string {
  for (const [label, v] of [["开始日期", dateFrom.value.trim()], ["结束日期", dateTo.value.trim()]] as const) {
    if (v && !isValidIsoDate(v)) return `${label}格式应为 YYYY-MM-DD`;
  }
  if (dateFrom.value.trim() && dateTo.value.trim() && dateFrom.value.trim() > dateTo.value.trim()) {
    return "开始日期不能晚于结束日期";
  }
  return "";
}

async function loadHistory(resetPage = false) {
  const dateErr = validateHistoryDates();
  if (dateErr) {
    historyError.value = dateErr;
    return;
  }
  if (resetPage) page.value = 1;
  historyLoading.value = true;
  historyError.value = "";
  try {
    historyData.value = await fetchAdminOrders({
      ...currentHistoryFilters(),
      page: page.value,
      page_size: PAGE_SIZE,
    });
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
    historyError.value = typeof detail === "string" ? detail : "历史订单加载失败，请重试";
  } finally {
    historyLoading.value = false;
  }
}

watch(viewMode, (mode) => {
  if (mode === "history" && !historyLoadedOnce) {
    historyLoadedOnce = true;
    void loadHistory();
  }
});
watch(historyStatus, () => {
  if (viewMode.value === "history") void loadHistory(true);
});

function gotoPage(p: number) {
  if (p < 1 || p > totalPages.value || p === page.value || historyLoading.value) return;
  page.value = p;
  void loadHistory();
}

const pageNumbers = computed(() => {
  const total = totalPages.value;
  const cur = page.value;
  const set = new Set<number>([1, total, cur - 1, cur, cur + 1]);
  return [...set].filter((n) => n >= 1 && n <= total).sort((a, b) => a - b);
});

const expandedHistoryOrder = computed(() =>
  historyData.value?.items.find((o) => o.id === expandedId.value) ?? null,
);

function toggleExpand(id: number) {
  expandedId.value = expandedId.value === id ? null : id;
}

async function onExportCsv() {
  if (exporting.value) return;
  const dateErr = validateHistoryDates();
  if (dateErr) {
    historyError.value = dateErr;
    return;
  }
  exporting.value = true;
  historyError.value = "";
  try {
    const blob = await exportOrdersCsv(currentHistoryFilters());
    const d = new Date();
    const name = `orders-${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, "0")}${String(d.getDate()).padStart(2, "0")}.csv`;
    if (typeof URL !== "undefined" && typeof URL.createObjectURL === "function") {
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = name;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }
    showNotice("CSV 已开始导出（UTF-8 可直接用 Excel 打开）");
  } catch {
    historyError.value = "导出失败，请检查网络后重试";
  } finally {
    exporting.value = false;
  }
}
</script>

<template>
  <div class="orders-root">
    <div class="d-topbar">
      <div class="top-left">
        <div>
          <div class="d-title">订单看板</div>
        </div>
        <div class="u-seg" role="tablist" aria-label="订单视图切换">
          <button
            type="button"
            role="tab"
            class="u-seg-item"
            :class="{ on: viewMode === 'board' }"
            :aria-selected="viewMode === 'board'"
            @click="viewMode = 'board'"
          >看板视图</button>
          <button
            type="button"
            role="tab"
            class="u-seg-item"
            :class="{ on: viewMode === 'history' }"
            :aria-selected="viewMode === 'history'"
            @click="viewMode = 'history'"
          >历史订单</button>
        </div>
      </div>
      <div class="top-right">
        <span class="date-text num">{{ dateNote }}</span>
        <template v-if="viewMode === 'board'">
          <div class="u-input search-box">
            <UiIcon name="search" :size="15" />
            <input v-model="orderSearch" type="text" placeholder="搜手机号 / 单号" aria-label="搜索手机号或单号" />
          </div>
        </template>
        <button v-else type="button" class="d-btn d-btn-o export-btn" :disabled="exporting" @click="onExportCsv">
          <UiIcon name="file" :size="15" />
          {{ exporting ? "导出中…" : "导出 CSV" }}
        </button>
      </div>
    </div>

    <div class="content-wrap">
      <!-- 状态条：操作成功提示（短暂）与错误（常驻至下次操作） -->
      <div v-if="noticeMsg" class="u-banner-ok" role="status">{{ noticeMsg }}</div>
      <div v-if="errorMsg" class="u-banner-err" role="alert">{{ errorMsg }}</div>

      <!-- ================= 看板视图 ================= -->
      <template v-if="viewMode === 'board'">
        <div v-if="board" class="stats-row">
          <div class="d-card stat-card">
            <div class="stat-label">待接单</div>
            <div class="serif stat-val pine">{{ board.pending.length }}</div>
          </div>
          <div class="d-card stat-card">
            <div class="stat-label">已接单　待上门</div>
            <div class="serif stat-val">{{ board.accepted.length }}</div>
          </div>
          <div class="d-card stat-card">
            <div class="stat-label">今日已完成</div>
            <div class="serif stat-val">{{ board.done_today.length }}</div>
          </div>
          <div class="d-card stat-card">
            <div class="stat-label">今日已付给居民</div>
            <div class="serif stat-val pine amt">¥{{ fmt2(board.today_settled_total) }}</div>
          </div>
        </div>

        <div v-if="board" class="cols">
          <div v-for="c in cols" :key="c.key" class="kcol">
            <div class="col-head">
              <span class="col-title">{{ c.title }}</span>
              <span class="u-badge" :class="c.badgeCls">{{ c.list.length }}</span>
            </div>

            <div v-if="c.list.length === 0" class="col-empty">暂时没有单</div>

            <!-- 已完成列紧凑卡 -->
            <div v-if="c.key === 'done'" v-for="o in c.list" :key="o.id" class="kcard done-card">
              <div class="k-top">
                <span class="u-badge" :class="o.settle_method === 'credit' ? 'u-badge-ochre' : 'u-badge-pine'">
                  {{ o.settle_method === "credit" ? "赊账挂账" : "已完成" }}
                </span>
                <span class="serif k-amt">¥{{ fmt2(o.settled_amount ?? o.total_estimated) }}</span>
              </div>
              <div class="k-summary">{{ o.summary }}</div>
              <div class="k-done-meta">
                {{ fmtClock(o.settled_at) ? `${fmtClock(o.settled_at)} 结算　` : "" }}{{ methodLabel(o.settle_method) || "已结算" }}
                <span v-if="Number(o.discount_amount || 0) > 0">　抹零 ¥{{ fmt2(o.discount_amount) }}</span>
              </div>
              <div v-if="o.contact_name || o.contact_phone" class="k-phone-plain">
                {{ o.contact_name }} {{ fmtPhone(o.contact_phone) }}
              </div>
              <div v-if="o.settlement_id" class="k-done-foot">
                <button type="button" class="link-btn void-done-link" @click="openVoid(o)">红冲</button>
              </div>
            </div>

            <!-- 待接/已接卡片 -->
            <div
              v-else
              v-for="o in c.list"
              :key="o.id"
              class="kcard"
              :class="{ overdue: !!overdueInfo(o) }"
            >
              <div class="k-top">
                <div class="k-tags">
                  <span class="u-badge" :class="o.type === 'pickup' ? 'u-badge-pine' : 'u-badge-gray'">
                    {{ orderTypeLabel(o.type) }}
                  </span>
                  <span v-if="overdueInfo(o)" class="u-badge u-badge-red">{{ overdueInfo(o)!.text }}</span>
                  <button
                    v-else
                    type="button"
                    class="k-no num"
                    title="点击复制单号"
                    :aria-label="`复制单号 ${o.order_no}`"
                    @click="copyOrderNo(o)"
                  >{{ o.order_no }}</button>
                </div>
                <div class="k-est">
                  <span v-if="o.estimate_pending && Number(o.total_estimated) === 0" class="k-est-l">待实称定价</span>
                  <template v-else>
                    <span class="k-est-l">预估 </span>
                    <span class="serif k-amt">¥{{ fmt2(o.total_estimated) }}</span>
                  </template>
                </div>
              </div>

              <div class="k-summary">{{ o.summary }}</div>

              <div class="k-phone-row">
                <div class="k-phone-left">
                  <span class="k-phone num">{{ fmtPhone(o.contact_phone) || "未留电话" }}</span>
                  <button
                    v-if="o.contact_phone"
                    type="button"
                    class="icon-btn soft"
                    title="复制手机号"
                    :aria-label="`复制手机号 ${o.contact_phone}`"
                    @click="copyPhone(o)"
                  ><UiIcon name="copy" :size="13" /></button>
                  <a
                    v-if="o.contact_phone"
                    class="icon-btn tel"
                    :href="`tel:${o.contact_phone}`"
                    title="拨打手机号"
                    :aria-label="`拨打手机号 ${o.contact_phone}`"
                  ><UiIcon name="phone" :size="13" /></a>
                  <span v-if="o.contact_name" class="k-cname">{{ o.contact_name }}</span>
                </div>
                <span v-if="o.verify_code" class="k-code">码 {{ o.verify_code }}</span>
              </div>

              <div class="k-slot" :class="{ 'k-slot-err': overdueInfo(o) }">
                <UiIcon name="clock" :size="13" />
                <span>
                  <template v-if="overdueInfo(o)">原定 {{ slotLabel(o) }}</template>
                  <template v-else>{{ slotLabel(o) }}</template>
                </span>
              </div>

              <div v-if="o.address" class="k-addr">
                <UiIcon name="pin" :size="12" />
                <span>{{ o.address }}</span>
              </div>

              <div v-if="o.remark" class="u-remind">备注：{{ o.remark }}</div>

              <div class="k-actions">
                <button
                  type="button"
                  class="d-btn d-btn-p k-btn-main"
                  :disabled="busy"
                  @click="c.key === 'pending' ? onAccept(o) : onDone(o)"
                >{{ c.key === "pending" ? "接单" : "去称重结算" }}</button>
                <button type="button" class="d-btn d-btn-o k-btn-sub" :disabled="busy" @click="openReslot(o)">改时间</button>
                <button type="button" class="d-btn d-btn-danger-o k-btn-cancel" :disabled="busy" @click="askCancel(o)">取消</button>
              </div>
            </div>
          </div>
        </div>
      </template>

      <!-- ================= 历史订单视图 ================= -->
      <template v-else>
        <div class="d-card hist-filter">
          <div class="u-seg hist-seg" role="tablist" aria-label="订单状态筛选">
            <button
              v-for="t in HIST_TABS"
              :key="t.key"
              type="button"
              role="tab"
              class="u-seg-item"
              :class="{ on: historyStatus === t.key }"
              :aria-selected="historyStatus === t.key"
              @click="historyStatus = t.key"
            >{{ t.label }}</button>
          </div>
          <div class="u-input h-q">
            <UiIcon name="search" :size="15" />
            <input
              v-model="historyQ"
              type="text"
              placeholder="电话 / 单号 / 地址"
              aria-label="历史订单关键字"
              @keyup.enter="loadHistory(true)"
            />
          </div>
          <div class="h-dates">
            <div class="u-input h-date">
              <input v-model="dateFrom" type="text" inputmode="numeric" placeholder="YYYY-MM-DD" aria-label="开始日期" @input="dateFrom = maskDateInput(dateFrom)" @keyup.enter="loadHistory(true)" />
              <UiIcon name="calendar" :size="14" />
            </div>
            <span class="h-to">至</span>
            <div class="u-input h-date">
              <input v-model="dateTo" type="text" inputmode="numeric" placeholder="YYYY-MM-DD" aria-label="结束日期" @input="dateTo = maskDateInput(dateTo)" @keyup.enter="loadHistory(true)" />
              <UiIcon name="calendar" :size="14" />
            </div>
          </div>
          <button type="button" class="d-btn d-btn-p query-btn" :disabled="historyLoading" @click="loadHistory(true)">查询</button>
        </div>

        <div v-if="historyError" class="u-banner-err" role="alert">{{ historyError }}</div>

        <!-- 桌面表格 -->
        <div v-if="!isMobile" class="d-card hist-table-card">
          <div class="tbl-scroll">
            <table class="tbl">
              <thead>
                <tr>
                  <th>单号</th>
                  <th>客户与联系电话</th>
                  <th>方式</th>
                  <th>明细摘要</th>
                  <th>预约时段</th>
                  <th>结算/预估</th>
                  <th>状态</th>
                  <th class="th-right">操作</th>
                </tr>
              </thead>
              <tbody>
                <template v-for="(o, idx) in historyData?.items ?? []" :key="o.id">
                  <tr :class="{ cancelled: o.status === 'cancelled', zebra: idx % 2 === 1 }">
                    <td class="num t-muted t-no">{{ o.order_no }}</td>
                    <td>
                      <template v-if="o.contact_name || o.contact_phone">
                        <div class="t-cname">{{ o.contact_name || "—" }}</div>
                        <div class="num t-phone">{{ fmtPhone(o.contact_phone) || "—" }}</div>
                      </template>
                      <div v-else class="t-no-contact">未留联系方式</div>
                    </td>
                    <td><span class="u-badge u-badge-gray">{{ orderTypeLabel(o.type) }}</span></td>
                    <td>{{ o.summary }}</td>
                    <td class="t-muted">{{ o.type === "dropoff" && slotLabel(o) === "未约时段" ? "到站自送" : slotLabel(o) }}</td>
                    <td>
                      <div class="serif t-amt">
                        {{ o.settled_amount !== null && o.settled_amount !== undefined ? `¥${fmt2(o.settled_amount)}` : (o.status === "cancelled" ? "—" : `¥${fmt2(o.total_estimated)}`) }}
                      </div>
                      <div class="t-sub">
                        <span v-if="o.status === 'done'">
                          {{ methodLabel(o.settle_method) || "已结算" }}{{ Number(o.discount_amount || 0) > 0 ? ` · 已抹零 ¥${fmt2(o.discount_amount)}` : "" }}
                        </span>
                        <span v-else-if="o.status === 'cancelled'">未结算</span>
                        <span v-else>预估</span>
                      </div>
                    </td>
                    <td><span class="u-badge" :class="statusBadgeCls(o.status)">{{ STATUS_TEXT[o.status] || o.status }}</span></td>
                    <td class="td-right">
                      <button type="button" class="link-btn" @click="toggleExpand(o.id)">
                        {{ expandedId === o.id ? "收起" : "详情" }}
                      </button>
                      <button
                        v-if="o.status === 'pending' || o.status === 'accepted'"
                        type="button"
                        class="link-btn muted-link"
                        @click="openReslot(o)"
                      >改期</button>
                      <button
                        v-if="o.status === 'done' && o.settlement_id"
                        type="button"
                        class="link-btn muted-link hist-void-btn"
                        @click="openVoid(o)"
                      >红冲</button>
                    </td>
                  </tr>
                  <tr v-if="expandedId === o.id" class="detail-tr">
                    <td colspan="8">
                      <div class="detail-grid">
                        <div><b>明细：</b>{{ o.items.map((it) => `${it.category_name} ${it.pricing_type === "unit" ? `×${it.quantity}${it.unit}` : (it.weight == null ? "待称" : `${it.weight}kg`)}（¥${fmt2(it.amount)}）`).join("、") }}</div>
                        <div><b>地址：</b>{{ o.address || "—" }}</div>
                        <div><b>备注：</b>{{ o.remark || "—" }}</div>
                        <div><b>核销码：</b><span class="num">{{ o.verify_code || "—" }}</span>　<b>预估合计：</b>¥{{ fmt2(o.total_estimated) }}</div>
                      </div>
                    </td>
                  </tr>
                </template>
              </tbody>
            </table>
          </div>
          <div v-if="historyLoading" class="hist-empty">加载中…</div>
          <div v-else-if="!historyData || historyData.items.length === 0" class="hist-empty">没有符合条件的历史订单</div>
          <div class="pager">
            <span>共 <b>{{ historyData?.total ?? 0 }}</b> 条记录　第 {{ page }} / {{ totalPages }} 页</span>
            <div class="pager-btns">
              <button type="button" class="pg-btn" :disabled="page <= 1 || historyLoading" aria-label="上一页" @click="gotoPage(page - 1)">‹</button>
              <button
                v-for="p in pageNumbers"
                :key="p"
                type="button"
                class="pg-btn"
                :class="{ on: p === page }"
                @click="gotoPage(p)"
              >{{ p }}</button>
              <button type="button" class="pg-btn" :disabled="page >= totalPages || historyLoading" aria-label="下一页" @click="gotoPage(page + 1)">›</button>
            </div>
          </div>
        </div>

        <!-- 手机卡片列表（390 无横向溢出） -->
        <div v-else class="hist-m-list">
          <div v-if="historyLoading" class="hist-empty">加载中…</div>
          <div v-else-if="!historyData || historyData.items.length === 0" class="hist-empty">没有符合条件的历史订单</div>
          <div v-for="o in historyData?.items ?? []" :key="o.id" class="d-card hist-m-card" :class="{ cancelled: o.status === 'cancelled' }">
            <div class="k-top">
              <span class="t-no num">{{ o.order_no }}</span>
              <span class="u-badge" :class="statusBadgeCls(o.status)">{{ STATUS_TEXT[o.status] }}</span>
            </div>
            <div class="k-summary">{{ o.summary }}</div>
            <div class="hm-meta">{{ orderTypeLabel(o.type) }} · {{ o.type === "dropoff" && slotLabel(o) === "未约时段" ? "到站自送" : slotLabel(o) }}</div>
            <div class="hm-row">
              <span class="num hm-phone">{{ o.contact_name || "—" }} {{ fmtPhone(o.contact_phone) }}</span>
              <span class="serif t-amt">
                {{ o.settled_amount != null ? `¥${fmt2(o.settled_amount)}` : `预估 ¥${fmt2(o.total_estimated)}` }}
              </span>
            </div>
            <div class="k-actions">
              <button type="button" class="d-btn d-btn-o hm-btn" @click="toggleExpand(o.id)">{{ expandedId === o.id ? "收起详情" : "查看详情" }}</button>
              <button v-if="o.status === 'pending' || o.status === 'accepted'" type="button" class="d-btn d-btn-p hm-btn" @click="openReslot(o)">改期</button>
              <button v-if="o.status === 'done' && o.settlement_id" type="button" class="d-btn d-btn-o hm-btn hist-void-btn" @click="openVoid(o)">红冲</button>
            </div>
            <div v-if="expandedId === o.id" class="detail-grid m-detail">
              <div><b>明细：</b>{{ o.items.map((it) => `${it.category_name} ${it.pricing_type === "unit" ? `×${it.quantity}${it.unit}` : (it.weight == null ? "待称" : `${it.weight}kg`)}`).join("、") }}</div>
              <div><b>地址：</b>{{ o.address || "—" }}</div>
              <div><b>备注：</b>{{ o.remark || "—" }}</div>
              <div><b>核销码：</b><span class="num">{{ o.verify_code || "—" }}</span></div>
            </div>
          </div>
          <div class="pager m-pager">
            <span>共 {{ historyData?.total ?? 0 }} 条 · {{ page }}/{{ totalPages }} 页</span>
            <div class="pager-btns">
              <button type="button" class="pg-btn" :disabled="page <= 1 || historyLoading" @click="gotoPage(page - 1)">上一页</button>
              <button type="button" class="pg-btn" :disabled="page >= totalPages || historyLoading" @click="gotoPage(page + 1)">下一页</button>
            </div>
          </div>
        </div>
      </template>
    </div>

    <div v-if="voidTarget" class="u-overlay" @click.self="!voiding && (voidTarget = null)">
      <div class="u-modal void-modal" role="dialog" aria-modal="true" aria-label="红冲结算单">
        <div class="void-modal-title">红冲结算单</div>
        <div class="void-modal-sub">单号 {{ voidTarget.order_no }} · 实付 ¥{{ fmt2(voidTarget.settled_amount || voidTarget.total_estimated) }}</div>
        <VoidPanel :busy="voiding" :error="voidError" @submit="onVoidSubmit" @cancel="voidTarget = null" />
      </div>
    </div>

    <!-- 改期自绘弹窗 -->
    <ReslotModal :order="reslotOrder" @close="reslotOrder = null" @saved="onReslotSaved" />

    <!-- 取消二次确认（文案如实说明通知边界） -->
    <div v-if="cancellingOrder" class="u-overlay" @click.self="cancellingOrder = null">
      <div class="u-modal cancel-modal" role="dialog" aria-modal="true" aria-labelledby="cancel-title">
        <div class="cancel-title" id="cancel-title">确认取消该订单？</div>
        <div class="cancel-body">{{ cancellingOrder.summary }} · {{ cancellingOrder.order_no }}</div>
        <div class="u-banner-err cancel-warn">
          站长取消不会自动发送微信通知给客户，请电话告知 {{ fmtPhone(cancellingOrder.contact_phone) || "客户" }}。
        </div>
        <div class="cancel-actions">
          <button type="button" class="d-btn d-btn-o" @click="cancellingOrder = null">再想想</button>
          <button type="button" class="d-btn d-btn-p" :disabled="busy" @click="doCancel">确认取消</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.orders-root { background: var(--paper); min-height: 100vh; display: flex; flex-direction: column; }
.top-left { display: flex; align-items: center; gap: 18px; flex-wrap: nowrap; }
.top-right { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.date-text { font-size: 13px; color: var(--ink-2); }
.search-box { width: 210px; background: var(--surface-soft); }
.pine { color: var(--pine); }
.content-wrap { flex: 1; padding: 20px 28px 28px; display: flex; flex-direction: column; gap: 16px; }

.stats-row { display: flex; gap: 14px; }
.stat-card { flex: 1; min-width: 0; padding: 10px 16px; display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.stat-label { font-size: 12px; color: var(--ink-3); }
.stat-val { font-size: 23px; font-weight: 700; white-space: nowrap; }
.stat-val.amt { font-size: 22px; }

.cols { display: flex; gap: 14px; align-items: flex-start; }
.kcol { flex: 1; min-width: 0; background: var(--board); border-radius: var(--r-md); padding: 12px; display: flex; flex-direction: column; gap: 10px; }
.col-head { display: flex; justify-content: space-between; align-items: center; padding: 2px 4px; }
.col-title { font-size: 14px; font-weight: 600; }
.col-empty { padding: 20px 8px; text-align: center; font-size: 13px; color: var(--ink-3); background: #fff; border-radius: 12px; }

.kcard { background: #fff; border: 1px solid var(--line-soft); border-radius: 12px; padding: 13px 14px; display: flex; flex-direction: column; gap: 9px; box-shadow: var(--shadow-card); }
.kcard.overdue { border-color: rgba(168, 55, 43, 0.45); background: #fffafa; }
.k-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.k-tags { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; min-width: 0; }
.k-no {
  border: none;
  background: transparent;
  padding: 4px 2px;
  font-size: 12px;
  color: var(--ink-3);
  cursor: pointer;
  white-space: nowrap;
  font-family: inherit;
  border-radius: var(--r-xs);
}
.k-no:hover { color: var(--pine); background: var(--pine-tint); }
.k-est { white-space: nowrap; }
.k-est-l { font-size: 12px; color: var(--ink-3); }
.k-amt { font-size: 18px; font-weight: 700; color: var(--pine); }
.done-card .k-amt { color: var(--ink); }
.k-summary { font-size: 14px; font-weight: 600; line-height: 1.45; word-break: break-word; }

.k-phone-row { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.k-phone-left { display: flex; align-items: center; gap: 6px; min-width: 0; flex-wrap: wrap; }
.k-phone { font-size: 14px; font-weight: 600; }
.k-cname { font-size: 12px; color: var(--ink-3); }
.k-code { font-size: 12px; color: var(--ink-3); white-space: nowrap; }

.icon-btn {
  width: 36px;
  height: 36px;
  border-radius: 8px;
  border: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  text-decoration: none;
  flex-shrink: 0;
}
.icon-btn.soft { background: var(--surface-soft); color: var(--ink-2); }
.icon-btn.tel { background: var(--pine-tint); color: var(--pine); }

.k-slot { font-size: 12px; color: var(--pine); display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
.k-slot-err { color: var(--danger); font-weight: 600; }
.k-addr { font-size: 12px; color: var(--ink-3); display: flex; align-items: center; gap: 4px; word-break: break-word; }
.k-phone-plain { font-size: 12px; color: var(--ink-3); margin-top: 3px; }
.k-done-meta { font-size: 12px; color: var(--ink-3); margin-top: 4px; }

.k-actions { display: flex; gap: 7px; border-top: 1px solid var(--line-soft); padding-top: 10px; margin-top: 2px; }
.k-actions .d-btn { height: 40px; min-height: 40px; border-radius: 9px; font-size: 13px; padding: 0 12px; }
.k-btn-main { flex: 1.3; }
.k-btn-sub { flex: 1; }

/* 历史 */
.hist-filter { padding: 14px 18px; display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }
.hist-seg { flex-wrap: wrap; }
.h-q { width: 210px; height: 40px; }
.h-dates { display: flex; align-items: center; gap: 6px; }
.h-date { width: 138px; height: 40px; }
.h-to { font-size: 13px; color: var(--ink-3); }
.query-btn { height: 40px; min-height: 40px; }

.hist-table-card { overflow: hidden; }
.tbl-scroll { width: 100%; }
.tbl { width: 100%; border-collapse: collapse; font-size: 13px; table-layout: auto; }
.tbl th { text-align: left; font-weight: 600; color: var(--ink-2); font-size: 12px; background: var(--surface-soft); padding: 12px 12px; white-space: nowrap; }
.tbl td { padding: 12px 12px; border-top: 1px solid var(--line-soft); vertical-align: top; }
.tbl tr.zebra { background: #fcfcfa; }
.tbl tr.cancelled { background: #f7f7f3; color: var(--ink-2); }
.th-right, .td-right { text-align: right; white-space: nowrap; }
.t-no { font-size: 12px; color: var(--ink-3); }
.t-muted { color: var(--ink-3); }
.t-cname { font-weight: 600; }
.t-no-contact { font-size: 12px; color: var(--ink-3); }
.t-phone { font-size: 12px; color: var(--ink-2); margin-top: 2px; }
.t-amt { font-weight: 700; font-size: 14px; }
.t-sub { font-size: 12px; color: var(--ink-3); margin-top: 3px; }
.link-btn { border: none; background: transparent; color: var(--pine); font-weight: 600; font-size: 13px; min-height: 36px; padding: 0 6px; }
.muted-link { color: var(--ink-3); font-weight: 500; }
.detail-tr td { background: var(--surface-soft); }
.detail-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px 18px; font-size: 13px; color: var(--ink-2); }
.hist-empty { padding: 24px; text-align: center; color: var(--ink-3); font-size: 14px; }

/* 改期弹窗（ReslotModal 子组件）桌面时段列表：圆角卡片边框容器 */
:deep(.reslot-modal .slot-listbox) {
  border: 1px solid var(--line-soft);
  border-radius: var(--r-sm);
  padding: 8px;
}

.pager { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; padding: 12px 18px; border-top: 1px solid var(--line-soft); font-size: 13px; color: var(--ink-2); }
.pager-btns { display: flex; gap: 6px; align-items: center; }
.pg-btn {
  min-width: 36px;
  min-height: 36px;
  height: 36px;
  border-radius: var(--r-xs);
  border: 1px solid var(--line);
  background: #fff;
  color: var(--ink);
  font-size: 13px;
  padding: 0 8px;
}
.pg-btn.on { background: var(--pine); border-color: var(--pine); color: #fff; font-weight: 600; }
.pg-btn:disabled { color: var(--ink-3); background: var(--surface-soft); border-color: var(--line-soft); opacity: 1; cursor: not-allowed; }

.hist-m-list { display: flex; flex-direction: column; gap: 12px; }
.hist-m-card { padding: 14px; display: flex; flex-direction: column; gap: 8px; }
.hm-meta { font-size: 12px; color: var(--ink-3); }
.hm-row { display: flex; justify-content: space-between; align-items: center; font-size: 13px; gap: 8px; flex-wrap: wrap; }
.hm-phone { font-size: 13px; font-weight: 600; }
.hm-btn { flex: 1; font-size: 13px; }
.m-detail { grid-template-columns: 1fr; font-size: 12px; padding-top: 6px; border-top: 1px solid var(--line-soft); }
.m-pager { background: #fff; border-radius: 12px; border: 1px solid var(--line-soft); }

.cancel-modal { max-width: 440px; }
.cancel-title { font-size: 18px; font-weight: 700; }
.cancel-body { margin-top: 10px; font-size: 14px; color: var(--ink-2); word-break: break-word; }
.cancel-warn { margin-top: 14px; }
.cancel-actions { display: flex; justify-content: flex-end; gap: 10px; margin-top: 20px; }

@media (max-width: 1100px) and (min-width: 769px) {
  .stats-row { flex-wrap: wrap; }
  .stat-card { flex: 1 1 45%; }
  .cols { flex-wrap: wrap; }
  .kcol { flex: 1 1 45%; }
  .tbl { font-size: 12px; }
  .tbl th, .tbl td { padding: 10px 8px; }
  .t-no { display: none; }
}

@media (max-width: 768px) {
  .content-wrap { padding: 12px 12px 20px; gap: 12px; }
  .top-left { flex-wrap: wrap; gap: 8px 12px; }
  .top-left .d-sub { white-space: nowrap; font-size: 12px; }
  .top-right { width: 100%; justify-content: space-between; }
  .search-box { flex: 1; width: auto; min-width: 0; }
  .date-text { font-size: 12px; }
  .stats-row { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
  .stat-card { padding: 10px 12px; flex-direction: column; align-items: flex-start; gap: 4px; }
  .stat-label { white-space: nowrap; }
  .stat-val { font-size: 20px; }
  .stat-val.amt { font-size: 19px; }
  .cols { flex-direction: column; gap: 14px; }
  .kcol { width: 100%; }
  .k-actions .d-btn { min-height: 44px; height: 44px; font-size: 14px; }
  .icon-btn { width: 40px; height: 40px; }
  .hist-filter { padding: 12px; gap: 10px; }
  .hist-seg { width: 100%; }
  .hist-seg .u-seg-item { flex: 1; padding: 0 8px; min-height: 40px; }
  .h-q { width: 100%; }
  .h-dates { width: 100%; }
  .h-date { flex: 1; width: auto; min-width: 0; }
  .query-btn { width: 100%; min-height: 44px; height: 44px; }
  .detail-grid { grid-template-columns: 1fr; }
}
.void-modal { max-width: 420px; }
.void-modal-title { font-size: 16px; font-weight: 700; color: var(--ink); }
.void-modal-sub { margin-top: 6px; font-size: 13px; color: var(--ink-2); }
.k-done-foot { margin-top: 4px; display: flex; justify-content: flex-end; }
</style>