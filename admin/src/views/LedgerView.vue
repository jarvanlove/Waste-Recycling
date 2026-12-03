<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { createSale, fetchLedger, type Ledger } from "../api/ledger";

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

const now = new Date();
const dateNote = `${now.getMonth() + 1}月${now.getDate()}日`;

let reloadSeq = 0; // 只允许最新一轮 GET 更新页面（防旧响应盖新）
async function reload() {
  const my = ++reloadSeq;
  const data = await fetchLedger();
  if (my === reloadSeq) ledger.value = data;
}
onMounted(() => {
  reload().catch(() => {
    errorMsg.value = "流水账加载失败，请刷新重试";
  });
});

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

// 周图几何（原型：基线 150、顶 20、柱宽 6、双柱组）
const chart = computed(() => {
  const week = ledger.value?.week ?? [];
  const max = Math.max(1, ...week.flatMap((w) => [Number(w.expense), Number(w.income)]));
  const base = 150;
  const scale = (v: number) => (v / max) * (base - 20);
  const width = 46 + week.length * 84 + 6;
  return { week, base, scale, width };
});

function openSale() {
  saleAmount.value = "";
  saleMemo.value = "";
  saleMethod.value = "wechat_transfer";
  saleMsg.value = "";
  saleOpen.value = true;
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
  saving.value = true;
  try {
    await createSale({
      amount: amount.toFixed(2),
      memo: saleMemo.value.trim(),
      method: saleMethod.value,
    });
    saleOpen.value = false;
    paidNotice.value = `已入账 ¥ ${fmtMoney(amount)}（${methodText(saleMethod.value)}）`;
    errorMsg.value = "";
    try {
      await reload();
    } catch {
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
        <span class="c-type">{{ r.kind === "income" ? "卖货收入" : "收货付款" }}</span>
        <span class="c-memo">{{ r.memo }}</span>
        <span class="c-amt" :class="{ 'c-amt-in': r.kind === 'income' }">
          {{ r.kind === "income" ? "+" : "-" }}¥ {{ fmtMoney(r.amount) }}
        </span>
        <span class="c-method">{{ methodText(r.method) }}</span>
      </div>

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
        <input v-model="saleAmount" class="sale-amount-input" type="text" inputmode="decimal" placeholder="0.00" />
        <div class="field-label">摘要</div>
        <input v-model="saleMemo" class="sale-memo-input" type="text" placeholder="卖给下游打包站（黄板纸 1.2 吨）" />
        <div class="field-label">结算方式</div>
        <div class="radio-row">
          <label class="radio-item" @click="saleMethod = 'wechat_transfer'">
            <span class="radio-dot" :class="{ 'radio-dot-on': saleMethod === 'wechat_transfer' }">
              <span v-if="saleMethod === 'wechat_transfer'" class="radio-inner"></span>
            </span>
            微信转账
          </label>
          <label class="radio-item" @click="saleMethod = 'cash'">
            <span class="radio-dot" :class="{ 'radio-dot-on': saleMethod === 'cash' }">
              <span v-if="saleMethod === 'cash'" class="radio-inner"></span>
            </span>
            现金
          </label>
        </div>
        <div v-if="saleMsg" class="modal-msg">{{ saleMsg }}</div>
        <div class="modal-btns">
          <button class="modal-btn btn-solid" :disabled="saving" @click="submitSale">
            {{ saving ? "入账中…" : "确认入账" }}
          </button>
          <button class="modal-btn btn-line" @click="saleOpen = false">取消</button>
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

.radio-row {
  display: flex;
  gap: 20px;
  margin-top: 8px;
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
</style>
