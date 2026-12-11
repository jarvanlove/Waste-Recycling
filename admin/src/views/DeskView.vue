<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { fetchTodayPrices, type TodayPriceItem } from "../api/prices";
import { fetchAdminOrder } from "../api/orders";
import {
  createSettlement,
  fetchTodaySummary,
  type SettleItemIn,
  type TodaySummary,
} from "../api/settlements";

interface BillLine {
  key: number;
  category_id: number;
  name: string;
  qty: number;
  unit: string;
  pricingType: string;
  price: string;
  amount: string; // 行级 half-up 后两位
  edited: boolean; // 站长手改过单价才作为 override 发送（否则服务端取称重日价）
}

const route = useRoute();

// 幂等键生成：randomUUID 仅安全上下文（HTTPS/localhost）可用，LAN HTTP 管理端
//（如 http://192.168.1.10）会抛错 → getRandomValues 兜底（非安全上下文亦可用）
function newIdemKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  bytes[6] = (bytes[6]! & 0x0f) | 0x40;
  bytes[8] = (bytes[8]! & 0x3f) | 0x80;
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0"));
  return `${hex.slice(0, 4).join("")}-${hex.slice(4, 6).join("")}-${hex.slice(6, 8).join("")}-${hex.slice(8, 10).join("")}-${hex.slice(10, 16).join("")}`;
}

const priceItems = ref<TodayPriceItem[]>([]);
const selected = ref<TodayPriceItem | null>(null);
const qty = ref("");
const priceEdit = ref(""); // 手改单价；空 = 用今日价
const bill = ref<BillLine[]>([]);
const payMethod = ref<"wechat_transfer" | "cash">("wechat_transfer");
const paid = ref<{ orderNo: string; amount: string; methodText: string } | null>(null);
const paying = ref(false);
const msg = ref("");
const summary = ref<TodaySummary | null>(null);
const completingOrder = ref<{ id: number; orderNo: string } | null>(null);
// 幂等键不变量：一张账单一个键。只在账单清空（resetOrder：再开一单/路由切换）时重新生成；
// 入账失败账单保留，重试用同键 → 服务端重放原结算而非重复入账
const idempotencyKey = ref(newIdemKey());
let lineKey = 0;
// 结算结果未明（请求无响应/网络错误，服务端可能已入账）时锁定账单：禁止改单，
// 只允许原样重试（同键安全重放）或再开一单。防止「改单后同键重试拿到旧回执」（对抗审查 0.11.0）
const billLocked = ref(false);
// 入账请求在途（paying）、结果未明锁单（billLocked）或已入账（paid）时禁止改单：
// 防止慢请求期间改重量后同键重试，拿到与界面不一致的旧回执（0.18.0 三镜 high）
const editLocked = computed(() => paying.value || billLocked.value || paid.value !== null);
// 0.18.0 称重台体验：品类搜索 + 选品/入行自动聚焦称重框 + 点击明细行回填修正
const catQuery = ref("");
const qtyInput = ref<HTMLInputElement | null>(null);

function focusQty(selectAll = false) {
  void nextTick(() => {
    qtyInput.value?.focus();
    if (selectAll) qtyInput.value?.select();
  });
}

const now = new Date();
const dateNote = `${now.getMonth() + 1}月${now.getDate()}日`;

// 与服务端一致：单价(分)×数量(百分位)整数运算，行级 half-up 到分
function lineCents(price: number, quantity: number): number {
  const priceCents = Math.round(price * 100);
  const qtyH = Math.round(quantity * 100);
  const product = priceCents * qtyH;
  return Math.floor(product / 100) + ((product % 100) >= 50 ? 1 : 0);
}

const groups = computed(() => {
  const out: { name: string; items: TodayPriceItem[] }[] = [];
  for (const item of priceItems.value) {
    const name = item.parent_name ?? "其他";
    let g = out.find((x) => x.name === name);
    if (!g) {
      g = { name, items: [] };
      out.push(g);
    }
    g.items.push(item);
  }
  return out;
});

const filteredGroups = computed(() => {
  const q = catQuery.value.trim();
  if (!q) return groups.value;
  return groups.value
    .map((g) => ({
      name: g.name,
      items: g.items.filter((it) => it.category_name.includes(q) || g.name.includes(q)),
    }))
    .filter((g) => g.items.length > 0);
});

const unitPrice = computed(() => {
  if (!selected.value) return 0;
  const edited = parseFloat(priceEdit.value);
  return Number.isFinite(edited) && edited > 0 ? edited : Number(selected.value.unit_price);
});

const qtyNum = computed(() => parseFloat(qty.value));
const qtyValid = computed(() => Number.isFinite(qtyNum.value) && qtyNum.value > 0);
const isPiece = computed(() => selected.value?.pricing_type === "unit");
const lineAmount = computed(() =>
  qtyValid.value ? (lineCents(unitPrice.value, qtyNum.value) / 100).toFixed(2) : "0.00",
);
const total = computed(() =>
  (bill.value.reduce((s, l) => s + Math.round(Number(l.amount) * 100), 0) / 100).toFixed(2),
);

function pick(item: TodayPriceItem) {
  if (editLocked.value) return;
  selected.value = item;
  qty.value = "";
  priceEdit.value = "";
  msg.value = "";
  focusQty(true);
}

function editLine(line: BillLine) {
  if (editLocked.value) return;
  const found = priceItems.value.find((it) => it.category_id === line.category_id);
  // 预载订单中「今日未定价」的品类不在 priceItems 里，用行快照兜底回填，不丢原预估单价
  selected.value = found ?? {
    category_id: line.category_id,
    category_name: line.name,
    parent_name: null,
    pricing_type: line.pricingType,
    unit_price: line.price,
    prev_price: null,
    unit: line.unit,
  };
  qty.value = String(line.qty);
  priceEdit.value = line.edited || !found ? line.price : "";
  msg.value = "";
  focusQty(true);
}

function addLine() {
  msg.value = "";
  if (editLocked.value) {
    if (billLocked.value) msg.value = "结算结果未明，账单已锁定：请原样重试或再开一单";
    return;
  }
  if (!selected.value) return;
  if (!qtyValid.value) {
    msg.value = isPiece.value ? "请填写数量" : "请填写称重";
    return;
  }
  if (isPiece.value && !Number.isInteger(qtyNum.value)) {
    msg.value = "「" + selected.value.category_name + "」按件计价，数量需为整数";
    return;
  }
  if (!isPiece.value && !/^\d+(\.\d{1,2})?$/.test(String(qty.value).trim())) {
    msg.value = "称重最多两位小数";
    return;
  }
  const priceText = String(priceEdit.value).trim();
  if (priceText !== "") {
    if (!/^\d+(\.\d{1,2})?$/.test(priceText)) {
      msg.value = "单价最多两位小数";
      return;
    }
    if (Number(priceText) <= 0) {
      msg.value = "单价需大于 0";
      return;
    }
  }
  // 同品类加入即替换旧行（修正预载称重的自然操作），避免结算时重复品类 422
  const hasTodayPrice = priceItems.value.some((p) => p.category_id === selected.value!.category_id);
  bill.value = bill.value.filter((l) => l.category_id !== selected.value!.category_id);
  bill.value.push({
    key: ++lineKey,
    category_id: selected.value.category_id,
    name: selected.value.category_name,
    qty: qtyNum.value,
    unit: selected.value.unit,
    pricingType: selected.value.pricing_type,
    price: unitPrice.value.toFixed(2),
    amount: lineAmount.value,
    // 今日未定价品类即使清空改价框，也必须携带快照/手填单价，否则服务端 422（0.18.0 审查修复）
    edited: priceText !== "" || !hasTodayPrice,
  });
  qty.value = "";
  priceEdit.value = "";
  focusQty();
}

function removeLine(key: number) {
  if (editLocked.value) return;
  bill.value = bill.value.filter((l) => l.key !== key);
}

async function reloadSummary() {
  summary.value = await fetchTodaySummary();
}

// ?order= 模式：预载未成功前禁止收款，绝不静默降级为散客开单
const routeOrderId = computed(() => {
  const n = Number(route.query.order);
  return Number.isInteger(n) && n > 0 ? n : null;
});
const preloadReady = computed(
  () => routeOrderId.value === null || completingOrder.value?.id === routeOrderId.value,
);

async function confirmPay() {
  if (bill.value.length === 0 || paying.value || paid.value) return;
  if (!preloadReady.value) {
    msg.value = "订单尚未加载成功，无法结算该单";
    return;
  }
  paying.value = true;
  msg.value = "";
  const items: SettleItemIn[] = bill.value.map((l) => {
    const base: SettleItemIn =
      l.pricingType === "unit"
        ? { category_id: l.category_id, quantity: l.qty }
        : { category_id: l.category_id, weight: String(l.qty) };
    if (l.edited) base.unit_price = l.price; // 仅手改单价才发 override
    return base;
  });
  try {
    const result = await createSettlement({
      order_id: completingOrder.value ? completingOrder.value.id : null,
      items,
      method: payMethod.value,
      idempotency_key: idempotencyKey.value,
    });
    paid.value = {
      orderNo: result.order_no,
      amount: result.amount,
      methodText: result.method === "cash" ? "现金" : "微信转账",
    };
    await reloadSummary();
  } catch (err: unknown) {
    const resp = (err as { response?: { status?: number; data?: { detail?: unknown } } })?.response;
    const detail = resp?.data?.detail;
    if (typeof detail === "string") {
      msg.value = detail; // 服务端已给出明确结论（4xx），账单可继续编辑
    } else if (Array.isArray(detail)) {
      // FastAPI Pydantic 422 的 detail 为数组：属可修正的输入校验错误，绝不能误判锁单（0.18.0 审查修复）
      const first = detail[0] as { msg?: string } | undefined;
      msg.value = first?.msg ? `输入校验未通过：${first.msg}` : "输入校验未通过，请检查明细数值";
    } else if (resp?.status !== undefined && resp.status >= 400 && resp.status < 500) {
      msg.value = `结算请求被拒绝（${resp.status}），请检查账单后重试`;
    } else {
      // 结果未明（无响应 / 5xx）：请求可能已到达服务端 → 锁定账单，原样重试（同键重放）或再开一单
      billLocked.value = true;
      msg.value = "结算结果未明，账单已锁定：请原样重试或再开一单";
    }
  } finally {
    paying.value = false;
  }
}

function resetOrder() {
  bill.value = [];
  paid.value = null;
  qty.value = "";
  priceEdit.value = "";
  msg.value = "";
  completingOrder.value = null;
  billLocked.value = false;
  idempotencyKey.value = newIdemKey(); // 新账单换新键（见上方幂等键不变量注释）
}

async function loadOrder(orderId: number) {
  try {
    const order = await fetchAdminOrder(orderId);
    if (routeOrderId.value !== orderId) return; // 路由已切换，丢弃过期预载
    completingOrder.value = { id: order.id, orderNo: order.order_no };
    // 预载品类与数量，价格取今日价目（称重日价）；无今日价的品类才回退快照价作 override
    bill.value = order.items.map((it) => {
      const listItem = priceItems.value.find((p) => p.category_id === it.category_id);
      const qty = it.pricing_type === "unit" ? (it.quantity ?? 0) : Number(it.weight);
      const price = listItem ? Number(listItem.unit_price) : Number(it.unit_price);
      return {
        key: ++lineKey,
        category_id: it.category_id,
        name: it.category_name,
        qty,
        unit: it.unit,
        pricingType: it.pricing_type,
        price: price.toFixed(2),
        amount: (lineCents(price, qty) / 100).toFixed(2),
        edited: !listItem,
      };
    });
  } catch {
    completingOrder.value = null;
    bill.value = [];
    msg.value = "订单加载失败，无法完成该单，请刷新重试";
  }
}

watch(
  () => route.query.order,
  (val, old) => {
    if (val === old) return;
    resetOrder();
    if (routeOrderId.value !== null) void loadOrder(routeOrderId.value);
  },
);

onMounted(async () => {
  try {
    const today = await fetchTodayPrices();
    priceItems.value = today.items;
    if (today.items.length > 0) selected.value = today.items[0];
  } catch {
    msg.value = "加载失败，请刷新重试";
    return;
  }
  // 今日摘要独立加载：失败不阻塞开单
  reloadSummary().catch(() => {});
  if (routeOrderId.value !== null) await loadOrder(routeOrderId.value);
});

const fmt = (v: string | number) => Number(v).toFixed(2);
const fmtPrice = (v: string | number) => {
  const n = Number(v);
  return Number.isInteger(n) ? String(n) : n.toFixed(2);
};
</script>

<template>
  <div class="desk-page">
    <div class="head-row">
      <span class="head-title">称重结算台</span>
      <span class="head-note">今日价 · {{ dateNote }}，报价以实际称重日为准</span>
    </div>

    <div class="cols">
      <!-- 左：品类 -->
      <div class="cat-col">
        <div class="col-label">品类</div>
        <input v-model="catQuery" class="cat-search" type="search" placeholder="搜索品类或大类" aria-label="搜索品类或大类" />
        <div v-if="filteredGroups.length === 0" class="cat-empty">无匹配品类</div>
        <div v-for="g in filteredGroups" :key="g.name">
          <div class="cat-group-label">{{ g.name }}</div>
          <button
            v-for="it in g.items"
            :key="it.category_id"
            type="button"
            class="cat-item"
            :class="{ 'cat-item-on': selected?.category_id === it.category_id }"
            :disabled="editLocked"
            @click="pick(it)"
          >
            <span>{{ it.category_name }}</span>
            <span class="cat-item-price">¥{{ fmtPrice(it.unit_price) }}/{{ it.unit }}</span>
          </button>
        </div>
      </div>

      <!-- 中：称重 -->
      <div class="weigh-col">
        <div class="sel-name">
          {{ selected?.category_name ?? "—" }}（{{ isPiece ? "按件计" : "按重计" }}）
        </div>
        <div class="big-input-row">
          <input
            ref="qtyInput"
            v-model="qty"
            class="big-input"
            type="number"
            min="0"
            :step="isPiece ? '1' : '0.1'"
            placeholder="0"
            :disabled="editLocked"
            @keydown.enter="addLine"
          />
          <span class="big-unit">{{ isPiece ? "台" : "kg" }}</span>
        </div>
        <div class="price-row">
          <span>今日单价 ¥</span>
          <input v-model="priceEdit" class="price-input" type="number" min="0" step="0.1" :placeholder="selected ? String(selected.unit_price) : ''" :disabled="editLocked" @keydown.enter="addLine" />
          <span>/ {{ selected?.unit ?? "" }}（可手改）</span>
        </div>
        <div class="amount-label">本行金额</div>
        <span class="amount">¥ {{ lineAmount }}</span>
        <button class="add-btn" :class="{ 'add-btn-disabled': !qtyValid || editLocked }" @click="addLine">加入明细</button>
        <div v-if="msg" class="desk-msg">{{ msg }}</div>
      </div>

      <!-- 右：本单 -->
      <div class="bill-col">
        <div class="col-label">本单明细</div>

        <div v-if="paid" class="paid-box">
          <div class="paid-head">
            <svg width="16" height="16" viewBox="0 0 16 16" style="flex-shrink: 0">
              <circle cx="8" cy="8" r="7" fill="none" stroke="#2F5D3A" stroke-width="1.2" />
              <path d="M4.8 8.2 L7.2 10.5 L11.4 5.8" fill="none" stroke="#2F5D3A" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
            <span class="paid-title">已入账</span>
          </div>
          <div class="paid-detail">
            单号 {{ paid.orderNo }}<br />
            实付 <span class="paid-amt">¥ {{ fmt(paid.amount) }}</span>（{{ paid.methodText }}）
          </div>
          <button class="again-btn" @click="resetOrder">再开一单</button>
        </div>

        <div v-else>
          <div v-if="completingOrder" class="completing-note">
            完成订单 {{ completingOrder.orderNo }} — 明细已按预估预载，请按实际称重修正
          </div>
          <div v-if="bill.length === 0" class="bill-empty">还没有明细 — 称重后点「加入明细」</div>
          <div v-if="billLocked" class="locked-note">
            结算结果未明，账单已锁定 — 请勿改单。点「确认收款」原样重试（安全，不会重复入账），或「再开一单」放弃本单。
          </div>
          <div v-for="l in bill" :key="l.key" class="bill-row">
            <button type="button" class="bill-edit" :disabled="editLocked" title="点击回填称重栏修正" @click="editLine(l)">
              <span class="bill-name">{{ l.name }}</span>
              <span class="bill-qty">{{ l.qty }}{{ l.unit }} × ¥{{ fmtPrice(l.price) }}</span>
              <span class="bill-amt">¥{{ fmt(l.amount) }}</span>
            </button>
            <button class="bill-del" title="删除此行" :disabled="editLocked" @click="removeLine(l.key)">×</button>
          </div>
          <div class="total-row">
            <span class="total-label">合计</span>
            <span class="total-num">¥ {{ total }}</span>
          </div>

          <div class="field-label">结算方式</div>
          <div class="radio-row" :class="{ 'radio-row-locked': editLocked }">
            <label class="radio-item" @click="!editLocked && (payMethod = 'wechat_transfer')">
              <span class="radio-dot" :class="{ 'radio-dot-on': payMethod === 'wechat_transfer' }">
                <span v-if="payMethod === 'wechat_transfer'" class="radio-inner"></span>
              </span>
              微信转账
            </label>
            <label class="radio-item" @click="!editLocked && (payMethod = 'cash')">
              <span class="radio-dot" :class="{ 'radio-dot-on': payMethod === 'cash' }">
                <span v-if="payMethod === 'cash'" class="radio-inner"></span>
              </span>
              现金
            </label>
          </div>

          <button
            class="pay-btn"
            :class="{ 'pay-btn-disabled': bill.length === 0 || paying }"
            @click="confirmPay"
          >
            {{ paying ? "入账中…" : "确认收款" }}
          </button>
          <div v-if="paying" class="pay-progress"><div class="pay-progress-bar"></div></div>
        </div>

        <div class="summary">
          <span>今日摘要：已收 <span class="summary-num">{{ summary?.count ?? 0 }}</span> 单</span>
          <span>已付 <span class="summary-num">¥ {{ fmt(summary?.total ?? "0") }}</span></span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 与原型 dir-1-admin deskStyles 一致 */
.desk-page {
  background: #fafaf7;
  min-height: 100%;
  padding: 28px 32px 32px;
  color: #1a1a18;
}

.head-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding-bottom: 16px;
  border-bottom: 1px solid #1a1a18;
}

.head-title {
  font-size: 18px;
  letter-spacing: 0.1em;
}

.head-note {
  font-size: 14px;
  color: #55534c;
  letter-spacing: 0.05em;
}

.cols {
  display: flex;
  gap: 28px;
  margin-top: 24px;
  align-items: flex-start;
}

.col-label {
  font-size: 12px;
  color: #55534c;
  letter-spacing: 0.2em;
  margin-bottom: 10px;
}

.cat-col {
  width: 250px;
  flex-shrink: 0;
}

.cat-group-label {
  font-size: 12px;
  color: #55534c;
  letter-spacing: 0.25em;
  padding: 14px 0 4px;
}

.cat-search {
  width: 100%;
  box-sizing: border-box;
  border: none;
  border-bottom: 1px solid var(--hairline, rgba(26, 26, 24, 0.16));
  background: transparent;
  color: var(--ink, #1a1a18);
  font-family: inherit;
  font-size: 13px;
  padding: 6px 0;
}

.cat-empty {
  padding: 16px 0;
  font-size: 13px;
  color: var(--ink-soft, #55534c);
}

.cat-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  min-height: 44px;
  padding: 8px 0 8px 12px;
  cursor: pointer;
  border-top: none;
  border-right: none;
  border-left: 2px solid transparent;
  border-bottom: 1px solid rgba(26, 26, 24, 0.1);
  background: transparent;
  color: inherit;
  font-family: inherit;
  text-align: left;
  font-size: 14px;
}

.cat-item:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.cat-item:focus-visible,
.bill-edit:focus-visible,
.cat-search:focus-visible {
  outline: 2px solid var(--pine, #2f5d3a);
  outline-offset: 2px;
}

.cat-item-on {
  border-left: 2px solid #2f5d3a;
  color: #2f5d3a;
}

.cat-item-price {
  font-family: "Noto Serif SC", serif;
  font-size: 14px;
  font-variant-numeric: tabular-nums;
}

.weigh-col {
  flex: 1;
  min-width: 0;
  border-left: 1px solid rgba(26, 26, 24, 0.16);
  padding-left: 28px;
}

.sel-name {
  font-size: 14px;
  color: #55534c;
  letter-spacing: 0.1em;
}

.big-input-row {
  display: flex;
  align-items: baseline;
  gap: 12px;
  margin-top: 14px;
  border-bottom: 1px solid #1a1a18;
  padding-bottom: 8px;
}

.big-input {
  flex: 1;
  min-width: 0;
  border: none;
  background: transparent;
  font-family: "Noto Serif SC", serif;
  font-size: 56px;
  color: #1a1a18;
  text-align: right;
  outline: none;
  font-variant-numeric: tabular-nums;
}

.big-unit {
  font-size: 16px;
  color: #55534c;
  flex-shrink: 0;
}

.price-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 18px;
  font-size: 14px;
  color: #55534c;
}

.price-input {
  width: 90px;
  border: none;
  border-bottom: 1px solid rgba(26, 26, 24, 0.16);
  background: transparent;
  font-family: "Noto Serif SC", serif;
  font-size: 18px;
  color: #1a1a18;
  text-align: center;
  padding: 2px 0;
  outline: none;
  font-variant-numeric: tabular-nums;
}

.amount-label {
  font-size: 12px;
  color: #55534c;
  letter-spacing: 0.2em;
  margin-top: 34px;
}

.amount {
  display: block;
  font-family: "Noto Serif SC", serif;
  font-size: 72px;
  font-weight: 600;
  color: #2f5d3a;
  line-height: 1.15;
  margin-top: 4px;
  font-variant-numeric: tabular-nums;
}

.add-btn {
  margin-top: 22px;
  height: 48px;
  padding: 0 34px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid #1a1a18;
  color: #1a1a18;
  font-size: 15px;
  letter-spacing: 0.2em;
  background: transparent;
  border-radius: 3px;
  cursor: pointer;
  font-family: inherit;
}

.add-btn-disabled {
  border: 1px solid rgba(26, 26, 24, 0.16);
  color: #6e6c64;
}

.desk-msg {
  margin-top: 14px;
  font-size: 14px;
  color: #8a3b2e;
}

.bill-col {
  width: 330px;
  flex-shrink: 0;
  border-left: 1px solid rgba(26, 26, 24, 0.16);
  padding-left: 28px;
  display: flex;
  flex-direction: column;
}

.completing-note {
  font-size: 12px;
  color: #55534c;
  padding: 8px 0;
  border-bottom: 1px solid rgba(26, 26, 24, 0.1);
}

.bill-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 0;
  border-bottom: 1px solid rgba(26, 26, 24, 0.1);
  font-size: 14px;
}

.bill-edit {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  border: none;
  background: transparent;
  color: inherit;
  font-family: inherit;
  font-size: inherit;
  padding: 0;
  cursor: pointer;
  text-align: left;
}

.bill-edit:disabled {
  cursor: not-allowed;
}

.bill-name {
  flex: 1;
  min-width: 0;
}

.bill-qty {
  color: #55534c;
  font-size: 12px;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.bill-amt {
  font-family: "Noto Serif SC", serif;
  font-weight: 600;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.bill-del {
  width: 44px;
  height: 44px;
  margin: -10px -12px -10px 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #55534c;
  font-size: 16px;
  cursor: pointer;
  flex-shrink: 0;
  border: none;
  background: transparent;
}

.bill-empty {
  padding: 22px 0;
  font-size: 14px;
  color: #55534c;
  border-bottom: 1px solid rgba(26, 26, 24, 0.1);
}

.locked-note {
  padding: 12px 0;
  font-size: 13px;
  line-height: 1.8;
  color: #8a3b2e;
  border-bottom: 1px solid rgba(26, 26, 24, 0.1);
}

.radio-row-locked {
  opacity: 0.5;
  pointer-events: none;
}

.total-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding: 14px 0 4px;
}

.total-label {
  font-size: 14px;
}

.total-num {
  font-family: "Noto Serif SC", serif;
  font-size: 34px;
  font-weight: 600;
  color: #2f5d3a;
  font-variant-numeric: tabular-nums;
}

.field-label {
  font-size: 12px;
  color: #55534c;
  letter-spacing: 0.2em;
  margin-top: 20px;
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

.pay-btn {
  margin-top: 22px;
  height: 52px;
  width: 100%;
  background: #2f5d3a;
  color: #fafaf7;
  font-size: 16px;
  letter-spacing: 0.3em;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: 3px;
  cursor: pointer;
  font-family: inherit;
}

.pay-btn-disabled {
  background: #fafaf7;
  color: #6e6c64;
  border: 1px solid rgba(26, 26, 24, 0.16);
  cursor: default;
}

.pay-progress {
  margin-top: 8px;
  height: 2px;
  background: rgba(26, 26, 24, 0.1);
  overflow: hidden;
}

.pay-progress-bar {
  height: 100%;
  width: 40%;
  background: #2f5d3a;
  animation: pay-progress 650ms ease-out infinite;
}

@keyframes pay-progress {
  from {
    transform: translateX(-100%);
  }
  to {
    transform: translateX(350%);
  }
}

.summary {
  margin-top: 18px;
  padding-top: 14px;
  border-top: 1px solid rgba(26, 26, 24, 0.16);
  font-size: 14px;
  color: #55534c;
  display: flex;
  justify-content: space-between;
}

.summary-num {
  font-family: "Noto Serif SC", serif;
  color: #1a1a18;
  font-variant-numeric: tabular-nums;
}

.paid-box {
  padding: 26px 0 8px;
  border-bottom: 1px solid rgba(26, 26, 24, 0.1);
}

.paid-head {
  display: flex;
  align-items: center;
  gap: 8px;
}

.paid-title {
  font-size: 15px;
  color: #2f5d3a;
  letter-spacing: 0.15em;
}

.paid-detail {
  font-size: 14px;
  color: #55534c;
  margin-top: 10px;
  line-height: 1.9;
}

.paid-amt {
  font-family: "Noto Serif SC", serif;
  font-weight: 600;
  color: #2f5d3a;
  font-variant-numeric: tabular-nums;
}

.again-btn {
  margin-top: 16px;
  font-size: 14px;
  color: #1a1a18;
  border: none;
  border-bottom: 1px solid #1a1a18;
  padding: 0 0 2px;
  cursor: pointer;
  display: inline-block;
  background: transparent;
  font-family: inherit;
}
</style>
