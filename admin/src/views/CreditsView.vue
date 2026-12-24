<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import {
  exportCreditsCsv,
  fetchCreditRecords,
  fetchCredits,
  repayCredit,
  type CreditDetail,
  type CreditList,
} from "../api/credits";
import { calcRepayInput } from "../utils/credit-calc";
import { copyTextToClipboard } from "../utils/clipboard";
import UiIcon from "../components/UiIcon.vue";

const router = useRouter();

const list = ref<CreditList>({ items: [], total_balance: "0.00", customer_count: 0, month_repaid: "0.00" });
const detail = ref<CreditDetail | null>(null);
const selectedKey = ref("");
const keyword = ref("");
const loading = ref(true);
const detailLoading = ref(false);
const exporting = ref(false);
const error = ref("");
const notice = ref("");

const repayInput = ref("");
const repayMethod = ref<"wechat_transfer" | "cash">("wechat_transfer");
const repayTouched = ref(false);
const submitting = ref(false);
let repayKey = "";

function newKey(): string {
  return typeof crypto !== "undefined" && crypto.randomUUID
    ? crypto.randomUUID()
    : `repay-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

const sortBy = ref<"balance" | "age">("balance");

function ageDays(c: { last_debit_at: string | null }): number {
  if (!c.last_debit_at) return 0;
  const t = Date.parse(c.last_debit_at);
  if (Number.isNaN(t)) return 0;
  return Math.max(0, Math.floor((Date.now() - t) / 86400000));
}

function ageBadgeClass(c: { last_debit_at: string | null }): string {
  const d = ageDays(c);
  if (d >= 60) return "age-red";
  if (d >= 30) return "age-amber";
  return "";
}

const filteredItems = computed(() => {
  const q = keyword.value.trim().toLowerCase();
  const base = list.value.items.filter(
    (c) => !q || c.customer_name.toLowerCase().includes(q) || c.phone.toLowerCase().includes(q),
  );
  return [...base].sort((a, b) =>
    sortBy.value === "age"
      ? ageDays(b) - ageDays(a) || Number(b.balance) - Number(a.balance)
      : Number(b.balance) - Number(a.balance),
  );
});

const repayCalc = computed(() => calcRepayInput(detail.value?.balance || "0.00", repayInput.value));
const repayShowError = computed(
  () => (repayTouched.value || repayInput.value.trim() !== "") && !repayCalc.value.valid ? repayCalc.value.error : "",
);
const reversedRecords = computed(() => (detail.value ? [...detail.value.records].reverse() : []));

function fmtPhone(phone: string): string {
  return /^1\d{10}$/.test(phone) ? `${phone.slice(0, 3)} ${phone.slice(3, 7)} ${phone.slice(7)}` : phone || "未留电话";
}

function fmtTime(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 16).replace("T", " ");
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

async function selectCustomer(key: string, preserveInput = false) {
  selectedKey.value = key;
  detailLoading.value = true;
  error.value = "";
  try {
    detail.value = await fetchCreditRecords(key);
    if (!preserveInput) {
      repayInput.value = detail.value.balance;
      repayTouched.value = false;
      repayKey = newKey();
    }
  } catch (e: any) {
    detail.value = null;
    error.value = e?.response?.data?.detail || "加载客户往来账本失败";
  } finally {
    detailLoading.value = false;
  }
}

async function reloadList(keepSelection = true) {
  try {
    list.value = await fetchCredits();
    const items = list.value.items;
    const target = keepSelection && items.some((c) => c.customer_key === selectedKey.value)
      ? selectedKey.value
      : items[0]?.customer_key || "";
    if (target) {
      await selectCustomer(target, keepSelection && target === selectedKey.value);
    } else {
      selectedKey.value = "";
      detail.value = null;
    }
  } catch (e: any) {
    error.value = e?.response?.data?.detail || "加载欠款列表失败";
  }
}

onMounted(async () => {
  loading.value = true;
  repayKey = newKey();
  await reloadList(false);
  loading.value = false;
});

function fillFull() {
  if (!detail.value) return;
  repayInput.value = detail.value.balance;
  repayTouched.value = false;
}

async function submitRepay() {
  if (!detail.value || !repayCalc.value.valid || submitting.value) {
    repayTouched.value = true;
    return;
  }
  submitting.value = true;
  error.value = "";
  notice.value = "";
  try {
    const updated = await repayCredit({
      customer_key: detail.value.customer_key,
      amount: repayCalc.value.amountText,
      method: repayMethod.value,
      idempotency_key: repayKey || newKey(),
    });
    detail.value = updated;
    repayInput.value = updated.balance !== "0.00" ? updated.balance : "";
    repayTouched.value = false;
    repayKey = newKey();
    notice.value = updated.balance === "0.00"
      ? "还款已记入账本，该客户欠款已全部结清"
      : `还款已记入账本，剩余欠款 ¥${updated.balance}`;
    window.dispatchEvent(new CustomEvent("credits-changed"));
    await reloadList(true);
  } catch (e: any) {
    error.value = e?.response?.data?.detail || "记还款失败，请稍后重试";
  } finally {
    submitting.value = false;
  }
}

async function copyPhone() {
  const phone = detail.value?.phone;
  if (!phone) return;
  try {
    await navigator.clipboard.writeText(phone);
    notice.value = `已复制手机号 ${phone}`;
  } catch {
    notice.value = `手机号：${phone}`;
  }
}

async function copyBill() {
  const d = detail.value;
  if (!d) return;
  const siteBrand = "仓笑";
  const name = d.customer_name || "老板";
  const debits = d.records.filter((r) => r.kind === "debit").slice(-4);
  const lines = debits.map((r) => `· ${r.created_at.slice(5, 10).replace("-", "/")} 货款 ¥${r.amount}`);
  const text = [
    `【${siteBrand}】${name}您好，您当前未结货款 ¥${d.balance}。`,
    ...(lines.length ? ["近期挂账：", ...lines] : []),
    "方便时请微信转账或到站结清，谢谢支持！",
  ].join("\n");
  const ok = await copyTextToClipboard(text);
  if (ok) notice.value = "账单文案已复制，可直接粘贴到微信";
  else notice.value = `请手动复制：${text}`;
}

async function onExport() {
  exporting.value = true;
  try {
    const blob = await exportCreditsCsv();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "欠款客户表.csv";
    a.click();
    URL.revokeObjectURL(url);
  } catch {
    error.value = "导出失败，请稍后重试";
  } finally {
    exporting.value = false;
  }
}
</script>

<template>
  <div class="credits-page">
    <div class="d-topbar cr-topbar">
      <div>
        <h1 class="d-title">欠款管理</h1>
      </div>
      <button
        type="button"
        class="d-btn d-btn-o cr-export"
        :class="{ 'cr-export-disabled': list.customer_count === 0 }"
        :disabled="exporting || list.customer_count === 0"
        @click="onExport"
      >
        <UiIcon name="file" :size="16" /> {{ exporting ? "导出中…" : "导出欠款表" }}
      </button>
    </div>

    <div class="cr-body">
      <div v-if="error" class="u-banner-err cr-banner" role="alert">{{ error }}</div>
      <div v-if="notice" class="u-banner-ok cr-banner" role="status">{{ notice }}</div>

      <div class="sum-row cr-sum">
        <div class="d-card sum-cell">
          <div class="sum-info">
            <div class="sum-label">当前挂账总额</div>
          </div>
          <div class="sum-value ochre">¥{{ list.total_balance }}</div>
        </div>
        <div class="d-card sum-cell">
          <div class="sum-info">
            <div class="sum-label">有欠款客户</div>
          </div>
          <div class="sum-value">{{ list.customer_count }} <span class="unit">人</span></div>
        </div>
        <div class="d-card sum-cell">
          <div class="sum-info">
            <div class="sum-label">本月已收还款</div>
          </div>
          <div class="sum-value pine">¥{{ list.month_repaid || "0.00" }}</div>
        </div>
      </div>

      <!-- 0 欠款客户：统一一张空态引导卡，不再左右两张高度不齐的空卡 -->
      <section v-if="!loading && list.customer_count === 0" class="d-card cr-empty-all" aria-label="暂无欠款客户引导">
        <div class="cr-guide">
          <div class="cr-guide-badge" aria-hidden="true">账</div>
          <div class="cr-guide-title">暂无欠款客户</div>
          <p class="cr-guide-text">称重结算选「赊账挂账」即自动记账到客户名下。</p>
          <button type="button" class="d-btn d-btn-p cr-guide-btn" @click="router.push('/desk')">去称重结算台</button>
        </div>
      </section>

      <div v-else class="cr-cols">
        <section class="d-card cr-left" aria-label="欠款客户列表">
          <div class="cr-card-head">
            <h2>欠款客户</h2>
            <div class="cr-head-tools">
              <div class="cr-sort-seg" role="group" aria-label="欠款排序方式">
                <button type="button" :class="{ on: sortBy === 'balance' }" data-test="sort-balance" :aria-pressed="sortBy === 'balance'" @click="sortBy = 'balance'">按余额</button>
                <button type="button" :class="{ on: sortBy === 'age' }" data-test="sort-age" :aria-pressed="sortBy === 'age'" @click="sortBy = 'age'">按天数</button>
              </div>
              <div class="cr-search-wrap">
              <UiIcon name="search" :size="15" />
              <input
                v-model="keyword"
                type="text"
                class="u-input cr-search"
                placeholder="搜姓名或手机号"
                aria-label="搜索欠款客户"
              />
              </div>
            </div>
          </div>
          <div v-if="loading" class="cr-empty">加载中…</div>
          <template v-else-if="filteredItems.length === 0">
            <div class="cr-empty">{{ keyword.trim() ? "没有匹配的欠款客户，换个姓名或手机号试试" : "暂无欠款客户" }}</div>
          </template>
          <template v-else>
            <div class="cr-list-head" aria-hidden="true">
              <span>客户 / 联系电话</span><span>欠款余额</span>
            </div>
            <div class="cr-list">
              <button
                v-for="c in filteredItems"
                :key="c.customer_key"
                type="button"
                class="cr-cust"
                :class="{ on: c.customer_key === selectedKey }"
                :aria-pressed="c.customer_key === selectedKey"
                @click="selectCustomer(c.customer_key)"
              >
                <div class="cr-cust-main">
                  <div class="cr-cust-name">
                    <span>{{ c.customer_name || "未留姓名" }}</span>
                    <span v-if="c.last_debit_at" class="age-badge" :class="ageBadgeClass(c)" :title="`最近挂账 ${fmtTime(c.last_debit_at)}`">{{ ageDays(c) }} 天</span>
                  </div>
                  <div class="cr-cust-phone">{{ fmtPhone(c.phone) }}</div>
                </div>
                <div class="cr-cust-amt">¥{{ c.balance }}</div>
              </button>
            </div>
          </template>
        </section>

        <section class="d-card cr-right" aria-label="客户往来账本" :class="{ 'cr-right-empty': !detail }">
          <template v-if="detail">
            <div class="cr-ledger-head">
              <div>
                <h2>{{ detail.customer_name || "欠款客户" }} 往来账本</h2>
                <div class="cr-phone-line">
                  <span>{{ fmtPhone(detail.phone) }}</span>
                  <button v-if="detail.phone" type="button" class="cr-link" @click="copyPhone">复制号码</button>
                  <button type="button" class="cr-link cr-copy-bill" @click="copyBill">复制账单</button>
                </div>
              </div>
              <span class="u-badge u-badge-ochre cr-bal-badge">当前欠款 ¥{{ detail.balance }}</span>
            </div>

            <div class="repay-card">
              <div class="repay-title">记还款</div>
              <div class="repay-input-row">
                <div class="repay-input-box">
                  <span class="yen">¥</span>
                  <input
                    v-model="repayInput"
                    type="text"
                    inputmode="decimal"
                    class="repay-input"
                    placeholder="0.00"
                    aria-label="还款金额"
                    @blur="repayTouched = true"
                  />
                </div>
                <button type="button" class="u-chip" @click="fillFull">全部结清</button>
              </div>
              <div class="repay-methods" role="radiogroup" aria-label="还款收款方式">
                <button
                  type="button"
                  class="radio-item"
                  :class="{ on: repayMethod === 'wechat_transfer' }"
                  role="radio"
                  :aria-checked="repayMethod === 'wechat_transfer'"
                  @click="repayMethod = 'wechat_transfer'"
                >
                  <span class="radio-dot"></span>微信收到
                </button>
                <button
                  type="button"
                  class="radio-item"
                  :class="{ on: repayMethod === 'cash' }"
                  role="radio"
                  :aria-checked="repayMethod === 'cash'"
                  @click="repayMethod = 'cash'"
                >
                  <span class="radio-dot"></span>现金收到
                </button>
              </div>
              <div v-if="repayShowError" class="cr-err" role="alert">{{ repayShowError }}</div>
              <div v-else-if="repayCalc.valid" class="cr-after">还款后剩余欠款 ¥{{ repayCalc.afterText }}</div>
              <button
                type="button"
                class="d-btn d-btn-p repay-btn"
                :disabled="!repayCalc.valid || submitting"
                @click="submitRepay"
              >
                {{ submitting ? "记账中…" : `确认记还款 ¥${repayCalc.amountText}` }}
              </button>
            </div>

            <div class="cr-records">
              <div v-if="detailLoading" class="cr-empty">加载明细…</div>
              <div v-else-if="reversedRecords.length === 0" class="cr-empty">暂无往来流水</div>
              <div v-for="r in reversedRecords" :key="r.id" class="cr-rec">
                <div>
                  <div class="cr-rec-memo">
                    <span class="u-badge" :class="r.kind === 'debit' ? 'u-badge-ochre' : 'u-badge-pine'">
                      {{ r.kind === "debit" ? "赊账挂账" : "还款销账" }}
                    </span>
                    <span>{{ r.memo || (r.kind === "debit" ? "称重赊账" : "还款") }}</span>
                  </div>
                  <div class="cr-rec-time">{{ fmtTime(r.created_at) }} · 余 ¥{{ r.balance_after }}</div>
                </div>
                <div class="cr-rec-amt" :class="{ credit: r.kind === 'credit' }">
                  {{ r.kind === "debit" ? "+" : "-" }}¥{{ r.amount }}
                </div>
              </div>
            </div>
          </template>
          <div v-else class="cr-empty cr-empty-side">点击客户查看往来明细并记还款</div>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.credits-page { min-height: 100%; background: var(--board); }
.cr-topbar { justify-content: space-between; }
.cr-topbar .d-btn { display: inline-flex; align-items: center; gap: 6px; }
.cr-body { padding: 18px 22px 32px; }
.cr-banner { padding: 10px 14px; border-radius: var(--r-sm); margin-bottom: 12px; font-size: 14px; }
.cr-sum { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin-bottom: 18px; }
.sum-cell { padding: 14px 20px; display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.sum-label { font-size: 14px; font-weight: 600; color: var(--ink); }
.sum-value { font-family: var(--serif); font-size: 28px; font-weight: 700; font-variant-numeric: tabular-nums; white-space: nowrap; }
.sum-value .unit { font-size: 14px; font-family: var(--sans); font-weight: 500; }
.sum-value.ochre { color: var(--ochre); }
.sum-value.pine { color: var(--pine); }
.sum-sub { font-size: 12px; color: var(--ink-3); margin-top: 4px; }
.cr-empty-all { padding: 40px 24px 44px; }
.cr-cols { display: grid; grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr); gap: 18px; align-items: stretch; }
.cr-card-head h2, .cr-ledger-head h2 { margin: 0; font-size: 17px; font-weight: 700; }
.cr-left { overflow: hidden; display: flex; flex-direction: column; }
.cr-card-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; padding: 14px 18px; border-bottom: 1px solid var(--hairline-soft); }
.cr-list-head { display: flex; justify-content: space-between; padding: 8px 18px; background: var(--surface-soft); color: var(--ink-3); font-size: 12px; border-bottom: 1px solid var(--hairline-soft); }
.cr-search-wrap { display: flex; align-items: center; gap: 6px; width: 240px; max-width: 100%; padding: 0 12px; border: 1px solid var(--hairline); border-radius: var(--r-sm); background: #fff; color: var(--ink-3); }
.cr-search { border: none; box-shadow: none; background: transparent; height: 40px; padding: 0; font-size: 14px; flex: 1; min-width: 0; }
.cr-search:focus { outline: none; }
.cr-search-wrap:focus-within { border-color: var(--pine); }
.cr-list { display: flex; flex-direction: column; }
.cr-cust { display: flex; justify-content: space-between; align-items: center; gap: 12px; text-align: left; padding: 14px 18px; background: transparent; border: none; border-top: 1px solid var(--hairline-soft); cursor: pointer; color: var(--ink); font-family: inherit; min-height: 68px; }
.cr-cust:hover { background: var(--surface-soft); }
.cr-cust.on { background: var(--pine-tint); box-shadow: inset 3px 0 0 var(--pine); }
.cr-cust:focus-visible { outline: 2px solid var(--pine); outline-offset: -2px; }
.cr-cust-main { min-width: 0; }
.cr-cust-name { font-weight: 600; font-size: 15px; }
.cr-cust-phone { font-size: 12px; color: var(--ink-2); margin-top: 3px; font-variant-numeric: tabular-nums; }
.cr-cust-amt { font-family: var(--serif); font-size: 20px; font-weight: 700; color: var(--ochre); flex-shrink: 0; font-variant-numeric: tabular-nums; }
.cr-body > * { min-width: 0; }
.cr-left, .cr-right { min-width: 0; }
.cr-head-tools { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.cr-sort-seg { display: inline-flex; border: 1px solid var(--line, #d8d4cb); border-radius: 8px; overflow: hidden; }
.cr-sort-seg button { border: none; background: var(--card, #fff); color: var(--ink-2); font-size: 12px; padding: 6px 10px; min-height: 34px; cursor: pointer; }
.cr-sort-seg button.on { background: var(--pine); color: #fff; font-weight: 600; }
.cr-sort-seg button:focus-visible { outline: 2px solid var(--pine); outline-offset: -2px; }
.cr-cust-name { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.age-badge { font-size: 12px; padding: 1px 7px; border-radius: 999px; background: var(--paper-2, #f1efe9); color: var(--ink-2); font-weight: 500; }
.age-badge.age-amber { background: #f6ead4; color: #8a4f08; }
.age-badge.age-red { background: #f7e3de; color: #a6341f; font-weight: 600; }

.cr-right { padding: 18px; }
.cr-right .cr-guide { padding: 16px 8px; }
.cr-right-empty { display: flex; align-items: center; justify-content: center; min-height: 220px; }
.cr-ledger-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; flex-wrap: wrap; }
.cr-phone-line { display: flex; align-items: center; gap: 10px; font-size: 13px; color: var(--ink-2); margin-top: 6px; }
.cr-link { background: none; border: none; color: var(--pine); font-size: 13px; cursor: pointer; padding: 4px 2px; text-decoration: underline; }
.cr-bal-badge { font-size: 14px; padding: 5px 10px; font-weight: 700; }
.repay-card { margin-top: 16px; background: var(--ochre-bg); border: 1px solid rgba(134, 101, 29, 0.22); border-radius: var(--r-md); padding: 14px 16px; }
.repay-title { font-weight: 700; font-size: 14px; margin-bottom: 10px; }
.repay-input-row { display: flex; gap: 10px; align-items: center; }
.repay-input-box { flex: 1 1 200px; min-width: 0; display: flex; align-items: center; background: #fff; border: 1px solid var(--hairline); border-radius: var(--r-sm); padding: 0 12px; min-height: 48px; }
.repay-input-box:focus-within { border-color: var(--pine); }
.yen { font-size: 20px; font-weight: 700; margin-right: 6px; color: var(--ink-2); }
.repay-input { flex: 1; min-width: 0; border: none; outline: none; font-size: 24px; font-weight: 700; font-family: var(--serif); font-variant-numeric: tabular-nums; background: transparent; color: var(--ink); }
.repay-input-row .u-chip { min-height: 44px; cursor: pointer; }
.repay-methods { display: flex; gap: 10px; margin-top: 10px; flex-wrap: wrap; }
.radio-item { display: inline-flex; align-items: center; gap: 8px; min-height: 42px; padding: 8px 14px; border-radius: var(--r-sm); border: 1px solid var(--hairline); background: #fff; font-size: 14px; cursor: pointer; color: var(--ink); font-family: inherit; }
.radio-item.on { border-color: var(--pine); background: var(--pine-tint); color: var(--pine-deep); font-weight: 600; }
.radio-dot { width: 14px; height: 14px; border-radius: 50%; border: 1.5px solid var(--hairline); box-sizing: border-box; position: relative; }
.radio-item.on .radio-dot { border-color: var(--pine); }
.radio-item.on .radio-dot::after { content: ""; position: absolute; inset: 2.5px; border-radius: 50%; background: var(--pine); }
.cr-after { font-size: 12px; color: var(--ink-2); margin-top: 8px; }
.cr-err { font-size: 12px; color: var(--danger); margin-top: 8px; font-weight: 600; }
.repay-btn { width: 100%; justify-content: center; margin-top: 12px; min-height: 46px; font-size: 15px; }
.cr-records { margin-top: 14px; }
.cr-rec { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; padding: 12px 0; border-top: 1px solid var(--hairline-soft); }
.cr-rec-memo { display: flex; align-items: center; gap: 8px; font-size: 13px; font-weight: 500; flex-wrap: wrap; }
.cr-rec-time { font-size: 12px; color: var(--ink-3); margin-top: 4px; font-variant-numeric: tabular-nums; }
.cr-rec-amt { font-family: var(--serif); font-weight: 700; font-size: 18px; color: var(--ochre); white-space: nowrap; font-variant-numeric: tabular-nums; }
.cr-rec-amt.credit { color: var(--pine); }
.cr-empty { text-align: center; color: var(--ink-3); font-size: 14px; padding: 28px 16px; }
.cr-empty-side { padding: 32px 16px; flex: 1; display: flex; align-items: center; justify-content: center; }
/* 0 客户引导卡 */
.cr-guide { text-align: center; max-width: 520px; margin: 0 auto; }
.cr-guide-badge { width: 52px; height: 52px; margin: 0 auto 14px; border-radius: 16px; background: var(--pine-tint); color: var(--pine); font-size: 24px; font-weight: 700; display: flex; align-items: center; justify-content: center; }
.cr-guide-title { font-size: 17px; font-weight: 700; }
.cr-guide-text { font-size: 13px; color: var(--ink-2); line-height: 1.7; margin: 10px auto 18px; max-width: 340px; }
.cr-guide-btn { min-width: 200px; }
/* 0 数据导出禁用：实色浅灰底 + 深灰字，保持 ≥4.5:1 对比 */
.cr-export-disabled,
.cr-export-disabled:disabled {
  background: #F3F4F0;
  border-color: var(--line-soft);
  color: #555B53;
  opacity: 1;
  cursor: not-allowed;
  box-shadow: none;
}
@media (max-width: 900px) {
  .cr-cols { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 768px) {
  /* 手机端未选客户时不显示右侧空卡（0 客户引导卡除外） */
  .cr-right-empty { display: none; }
}
@media (max-width: 600px) {
  .cr-body { padding: 12px 12px 28px; }
  .cr-left, .cr-right { width: 100%; max-width: 100%; }
  .cr-card-head, .cr-ledger-head, .cr-rec { overflow-wrap: anywhere; }
  .cr-sum { grid-template-columns: 1fr; gap: 10px; }
  .sum-value { font-size: 22px; }
  .cr-search-wrap { width: 100%; }
  .repay-input-row { flex-wrap: wrap; }
  .repay-input-box { flex: 1 1 100%; width: 100%; }
  .repay-input { width: 0; }
  .cr-rec { flex-direction: row; align-items: center; }
}
</style>
