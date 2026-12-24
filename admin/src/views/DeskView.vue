<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { fetchTodayPrices, type TodayPriceItem } from "../api/prices";
import { fetchAdminOrder, fetchBoard, type BoardOrder } from "../api/orders";
import {
  createSettlement,
  fetchTodaySummary,
  voidSettlement,
  type SettlementPayload,
  type SettleItemIn,
  type TodaySummary,
} from "../api/settlements";
import { createMixedBatch } from "../api/mixed";
import { fetchSite } from "../api/settings";
import UiIcon from "../components/UiIcon.vue";
import ReceiptPaper from "../components/ReceiptPaper.vue";
import DupBar from "../components/DupBar.vue";
import VoidPanel from "../components/VoidPanel.vue";
import { computeMixedAmounts } from "../utils/credit-calc";
import { computeBillAmounts, roundDiscountChip, stepQty } from "../utils/desk-calc";
import { fmt2, fmtPhone, shortOrderNo } from "../utils/format";
import { useIsMobile } from "../utils/useMedia";

interface BillLine {
  key: number;
  category_id: number;
  name: string;
  qty: number;
  unit: string;
  pricingType: string;
  price: string;
  amount: string;
  edited: boolean; // 站长手改过单价（或品类无今日价）才作为 override 发送
}

interface LinkedOrderInfo {
  id: number;
  orderNo: string;
  type: string;
  contactName: string;
  contactPhone: string;
  address: string;
  remark: string;
  verifyCode: string;
}

const route = useRoute();
const router = useRouter();
const isMobile = useIsMobile(768);

// 幂等键：randomUUID 仅安全上下文可用，LAN HTTP 管理端用 getRandomValues 兜底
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
const priceEdit = ref("");
const bill = ref<BillLine[]>([]);
type PayMethod = "wechat_transfer" | "cash" | "credit";
const payMethod = ref<PayMethod>("wechat_transfer");
const mode = ref<"category" | "mixed">("category");
const mixedWeight = ref("");
const mixedGross = ref("");
const mixedDiscount = ref("");
const mixedRemark = ref("");
const mixedIdemKey = ref("");
const discountText = ref("");
const remarkText = ref("");
const walkinPhone = ref("");
const walkinName = ref("");
interface PaidReceipt {
  settlementId?: number;
  orderNo: string;
  amount: string;
  grossText: string;
  discountText: string;
  remark: string;
  methodText: string;
  dateText: string;
  verifyCode: string;
  lines: { label: string; amount: string }[];
  isCredit: boolean;
}
const paid = ref<PaidReceipt | null>(null);
const paying = ref(false);
const msg = ref("");
const msgKind = ref<"err" | "ok">("err");
const summary = ref<TodaySummary | null>(null);
const completingOrder = ref<LinkedOrderInfo | null>(null);
const idempotencyKey = ref(newIdemKey());
const mixedIdemKeyReady = mixedIdemKey.value || newIdemKey();
mixedIdemKey.value = mixedIdemKeyReady;
const siteInfo = ref<{ name: string; addr: string; phone: string } | null>(null);
let lineKey = 0;
// 结果未明（网络/5xx）时锁单：只允许同键重试或再开一单，禁止改明细/抹零/备注/支付方式的任何变动
const billLocked = ref(false);
const editLocked = computed(() => paying.value || billLocked.value || paid.value !== null);
const catQuery = ref("");
const qtyInput = ref<HTMLInputElement | null>(null);
const activeGroup = ref("全部");
const mobileBillOpen = ref(false);
const boardOrders = ref<BoardOrder[]>([]);
const orderPickerOpen = ref(false);
const noticeCopied = ref(false);
const editingKey = ref<number | null>(null);
const dupPrompt = ref<{ category_id: number; newQty: number } | null>(null);
const dupExisting = computed(() =>
  dupPrompt.value ? bill.value.find((l) => l.category_id === dupPrompt.value!.category_id) : undefined,
);
const voidOpen = ref(false);
const voiding = ref(false);
const voidError = ref("");
const voidDoneMsg = ref("");
const unweighedNames = ref<string[]>([]);

function focusQty(selectAll = false) {
  void nextTick(() => {
    qtyInput.value?.focus();
    if (selectAll) qtyInput.value?.select();
  });
}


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
  return groups.value
    .filter((g) => activeGroup.value === "全部" || g.name === activeGroup.value || q !== "")
    .map((g) => ({
      name: g.name,
      items: g.items.filter((it) => !q || it.category_name.includes(q) || g.name.includes(q)),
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
const amounts = computed(() => computeBillAmounts(bill.value, discountText.value));
const mixedAmounts = computed(() => computeMixedAmounts(mixedGross.value, mixedDiscount.value, mixedWeight.value));
const mixedHasInput = computed(() => Number(mixedWeight.value) > 0 && mixedAmounts.value.valid);

const topSub = computed(() =>
  mode.value === "mixed"
    ? "整包一口价收购 · 库存页拆包"
    : `今日已结 ${summary.value?.count ?? 0} 单 · 已付 ¥${fmt(summary.value?.total ?? "0")}`,
);

const REMARK_REASONS = ["凑整抹零", "杂质偏多", "老主顾价"];

// 金额输入即时过滤：只留数字与一个小数点，小数位最多两位（粘贴 37.019999999999996 → 37.01）
function moneyInput(e: Event, set: (v: string) => void) {
  const el = e.target as HTMLInputElement;
  const cleaned = el.value.replace(/[^\d.]/g, "");
  const dot = cleaned.indexOf(".");
  const next = dot === -1
    ? cleaned
    : cleaned.slice(0, dot + 1) + cleaned.slice(dot + 1).replace(/\./g, "").slice(0, 2);
  if (el.value !== next) el.value = next;
  set(next);
}

// 失焦格式化：合法数值补齐两位小数，空串保持空串
function moneyBlur(e: Event, set: (v: string) => void) {
  const el = e.target as HTMLInputElement;
  const v = el.value.trim();
  if (v === "") {
    set("");
    return;
  }
  if (/^\d+(\.\d{1,2})?$/.test(v)) set(Number(v).toFixed(2));
}

function toggleRemarkChip(rc: string) {
  if (editLocked.value) return;
  msg.value = "";
  if (remarkText.value.includes(rc)) {
    remarkText.value = remarkText.value.replace(rc, "").replace(/\s{2,}/g, " ").trim();
  } else {
    remarkText.value = remarkText.value ? `${remarkText.value} ${rc}` : rc;
  }
}

function nowText(): string {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

function methodLabel(m: string): string {
  if (m === "credit") return "赊账挂账";
  return m === "cash" ? "现金" : "微信转账";
}

function switchMode(next: "category" | "mixed") {
  if (editLocked.value || mode.value === next) return;
  resetOrder();
  mode.value = next;
}

function stepMixedWeight(delta: number) {
  if (editLocked.value) return;
  const cur = Math.round((Number(mixedWeight.value) || 0) * 100);
  const next = Math.max(0, cur + Math.round(delta * 100));
  mixedWeight.value = (next / 100).toFixed(2);
  msg.value = "";
}

function setMixedDiscount(kind: "integer" | "0.5" | "1") {
  if (editLocked.value) return;
  mixedDiscount.value = roundDiscountChip(mixedAmounts.value.grossText, kind);
  msg.value = "";
}

async function printReceipt() {
  window.print();
}
const total = computed(() => amounts.value.grossText);

const pendingLinkOptions = computed(() => boardOrders.value);

function pick(item: TodayPriceItem) {
  if (editLocked.value) return;
  selected.value = item;
  qty.value = "";
  priceEdit.value = "";
  msg.value = "";
  editingKey.value = null;
  dupPrompt.value = null;
  focusQty(true);
}

function applyStep(delta: number) {
  if (editLocked.value || !selected.value) return;
  qty.value = stepQty(qty.value, delta, isPiece.value ? "unit" : "weight");
}

function editLine(line: BillLine) {
  if (editLocked.value) return;
  const found = priceItems.value.find((it) => it.category_id === line.category_id);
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
  editingKey.value = line.key;
  dupPrompt.value = null;
  focusQty(true);
}

function makeLineFromInput(key: number): BillLine {
  const hasTodayPrice = priceItems.value.some((p) => p.category_id === selected.value!.category_id);
  return {
    key,
    category_id: selected.value!.category_id,
    name: selected.value!.category_name,
    qty: qtyNum.value,
    unit: selected.value!.unit,
    pricingType: selected.value!.pricing_type,
    price: unitPrice.value.toFixed(2),
    amount: lineAmount.value,
    edited: String(priceEdit.value).trim() !== "" || !hasTodayPrice,
  };
}

function resetWeighInput() {
  editingKey.value = null;
  dupPrompt.value = null;
  qty.value = "";
  priceEdit.value = "";
  focusQty();
}

function resolveDuplicate(action: "accumulate" | "overwrite") {
  if (editLocked.value || !dupPrompt.value || !selected.value) return;
  const idx = bill.value.findIndex((l) => l.category_id === dupPrompt.value!.category_id);
  if (idx < 0) {
    resetWeighInput();
    return;
  }
  const existing = bill.value[idx];
  const line = makeLineFromInput(existing.key);
  if (action === "accumulate") {
    const mergedQty = Math.round((existing.qty + dupPrompt.value.newQty) * 100) / 100;
    line.qty = mergedQty;
    line.amount = (lineCents(unitPrice.value, mergedQty) / 100).toFixed(2);
    line.edited = line.edited || existing.edited;
  }
  bill.value.splice(idx, 1, line);
  msg.value = "";
  resetWeighInput();
}

function cancelDuplicate() {
  resetWeighInput();
}

async function onVoidSubmit(reason: string) {
  if (voiding.value || !paid.value?.settlementId) return;
  voiding.value = true;
  voidError.value = "";
  try {
    const res = await voidSettlement(paid.value.settlementId, reason);
    const reverted = res.order_status === "accepted";
    resetOrder();
    voidDoneMsg.value = reverted ? "已红冲，库存与台账已回冲，原预约单已退回待称重" : "已红冲，库存与台账已同步回冲";
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
    voidError.value = typeof detail === "string" ? detail : "红冲失败，请检查网络后重试";
  } finally {
    voiding.value = false;
  }
}

function addLine() {
  msg.value = "";
  if (editLocked.value) {
    if (billLocked.value) {
      msgKind.value = "err";
      msg.value = "结算结果未明，账单已锁定：请原样重试或再开一单";
    }
    return;
  }
  if (!selected.value) return;
  if (!qtyValid.value) {
    msgKind.value = "err";
    msg.value = isPiece.value ? "请填写数量" : "请填写称重";
    return;
  }
  if (isPiece.value && !Number.isInteger(qtyNum.value)) {
    msgKind.value = "err";
    msg.value = "「" + selected.value.category_name + "」按件计价，数量需为整数";
    return;
  }
  if (!isPiece.value && !/^\d+(\.\d{1,2})?$/.test(String(qty.value).trim())) {
    msgKind.value = "err";
    msg.value = "称重最多两位小数";
    return;
  }
  const priceText = String(priceEdit.value).trim();
  if (priceText !== "") {
    if (!/^\d+(\.\d{1,2})?$/.test(priceText)) {
      msgKind.value = "err";
      msg.value = "单价最多两位小数";
      return;
    }
    if (Number(priceText) <= 0) {
      msgKind.value = "err";
      msg.value = "单价需大于 0";
      return;
    }
  }
  if (editingKey.value !== null && bill.value.some((l) => l.key === editingKey.value)) {
    const idx = bill.value.findIndex((l) => l.key === editingKey.value);
    bill.value.splice(idx, 1, makeLineFromInput(editingKey.value));
    resetWeighInput();
    return;
  }
  editingKey.value = null;
  const existingIdx = bill.value.findIndex((l) => l.category_id === selected.value!.category_id);
  if (existingIdx >= 0) {
    dupPrompt.value = { category_id: selected.value.category_id, newQty: qtyNum.value };
    return;
  }
  bill.value.push(makeLineFromInput(++lineKey));
  resetWeighInput();
}

function removeLine(key: number) {
  if (editLocked.value) return;
  bill.value = bill.value.filter((l) => l.key !== key);
  if (editingKey.value === key) editingKey.value = null;
}

function setDiscountChip(kind: "integer" | "0.5" | "1") {
  if (editLocked.value) return;
  discountText.value = roundDiscountChip(amounts.value.grossText, kind);
  msg.value = "";
}

async function reloadSummary() {
  summary.value = await fetchTodaySummary();
}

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
    msgKind.value = "err";
    msg.value = "订单尚未加载成功，无法结算该单";
    return;
  }
  if (!amounts.value.valid) {
    msgKind.value = "err";
    msg.value = amounts.value.error || "优惠金额有误";
    return;
  }
  let payloadPhone: string | undefined;
  if (!completingOrder.value) {
    const wp = walkinPhone.value.trim();
    if (wp) {
      if (!/^1\d{10}$/.test(wp)) {
        msgKind.value = "err";
        msg.value = "散客手机号需为 11 位手机号";
        return;
      }
      payloadPhone = wp;
    }
  }
  const effectivePhone = (payloadPhone || completingOrder.value?.contactPhone || "").trim();
  if (payMethod.value === "credit") {
    if (!/^1\d{10}$/.test(effectivePhone)) {
      msgKind.value = "err";
      msg.value = "赊账挂账请先填写客户 11 位手机号";
      return;
    }
    if (!payloadPhone && completingOrder.value?.contactPhone) payloadPhone = completingOrder.value.contactPhone;
    if (!payloadPhone) payloadPhone = effectivePhone;
  }
  paying.value = true;
  msg.value = "";
  const items: SettleItemIn[] = bill.value.map((l) => {
    const base: SettleItemIn =
      l.pricingType === "unit"
        ? { category_id: l.category_id, quantity: l.qty }
        : { category_id: l.category_id, weight: String(l.qty) };
    if (l.edited) base.unit_price = l.price;
    return base;
  });
  const payload: SettlementPayload = {
    order_id: completingOrder.value ? completingOrder.value.id : null,
    items,
    method: payMethod.value,
    idempotency_key: idempotencyKey.value,
  };
  if (amounts.value.discountCents > 0) payload.discount_amount = amounts.value.discountText;
  if (remarkText.value.trim()) payload.remark = remarkText.value.trim();
  if (payloadPhone) {
    payload.contact_phone = payloadPhone;
    if (walkinName.value.trim()) payload.contact_name = walkinName.value.trim();
  }
  try {
    const result = await createSettlement(payload);
    paid.value = {
      settlementId: result.id,
      orderNo: result.order_no,
      amount: result.amount,
      grossText: result.gross_amount ?? amounts.value.grossText,
      discountText: result.discount_amount ?? amounts.value.discountText,
      remark: remarkText.value.trim(),
      methodText: methodLabel(result.method || payMethod.value),
      dateText: nowText(),
      verifyCode: completingOrder.value?.verifyCode || "",
      lines: bill.value.map((l) => ({
        label: `${l.name} ${l.qty}${l.unit} × ¥${fmtPrice(l.price)}`,
        amount: `¥${fmt(l.amount)}`,
      })),
      isCredit: payMethod.value === "credit" || result.method === "credit",
    };
    mobileBillOpen.value = false;
    await reloadSummary().catch(() => {});
  } catch (err: unknown) {
    const resp = (err as { response?: { status?: number; data?: { detail?: unknown } } })?.response;
    const detail = resp?.data?.detail;
    msgKind.value = "err";
    if (typeof detail === "string") {
      msg.value = detail;
    } else if (Array.isArray(detail)) {
      const first = detail[0] as { msg?: string } | undefined;
      msg.value = first?.msg ? `输入校验未通过：${first.msg}` : "输入校验未通过，请检查明细数值";
    } else if (resp?.status !== undefined && resp.status >= 400 && resp.status < 500) {
      msg.value = `结算请求被拒绝（${resp.status}），请检查账单后重试`;
    } else {
      billLocked.value = true;
      msg.value = "结算结果未明，账单已锁定：请原样重试或再开一单";
    }
  } finally {
    paying.value = false;
  }
}

async function confirmMixed() {
  if (paying.value || paid.value) return;
  const phone = walkinPhone.value.trim();
  if (phone && !/^1\d{10}$/.test(phone)) {
    msgKind.value = "err";
    msg.value = "手机号需为 11 位手机号";
    return;
  }
  if (payMethod.value === "credit" && !/^1\d{10}$/.test(phone)) {
    msgKind.value = "err";
    msg.value = "赊账挂账请先填写客户 11 位手机号";
    return;
  }
  if (!mixedHasInput.value) {
    msgKind.value = "err";
    msg.value = mixedAmounts.value.error || "请填写混装总重量与一口价金额";
    return;
  }
  paying.value = true;
  msg.value = "";
  try {
    const batch = await createMixedBatch({
      total_weight: Number(mixedWeight.value).toFixed(2),
      gross_amount: mixedAmounts.value.grossText,
      discount_amount: mixedAmounts.value.discountText,
      method: payMethod.value,
      contact_name: walkinName.value.trim() || undefined,
      contact_phone: phone || undefined,
      memo: mixedRemark.value.trim() || undefined,
      idempotency_key: mixedIdemKey.value,
    });
    paid.value = {
      orderNo: batch.batch_no,
      amount: batch.amount,
      grossText: batch.gross_amount,
      discountText: batch.discount_amount,
      remark: mixedRemark.value.trim(),
      methodText: methodLabel(batch.method || payMethod.value),
      dateText: nowText(),
      verifyCode: "",
      lines: [{
        label: `混装统货 ${Number(batch.total_weight).toFixed(2)}kg（参考均价约 ¥${mixedAmounts.value.refPriceText}/kg）`,
        amount: `¥${fmt(batch.gross_amount)}`,
      }],
      isCredit: payMethod.value === "credit" || batch.method === "credit",
    };
    await reloadSummary().catch(() => {});
  } catch (err: unknown) {
    const resp = (err as { response?: { status?: number; data?: { detail?: unknown } } })?.response;
    const detail = resp?.data?.detail;
    msgKind.value = "err";
    if (typeof detail === "string") msg.value = detail;
    else if (resp?.status !== undefined && resp.status >= 400 && resp.status < 500) msg.value = `入账请求被拒绝（${resp.status}），请检查重量与金额`;
    else {
      billLocked.value = true;
      msg.value = "入账结果未明，本单已锁定：请原样重试或再开一单";
    }
  } finally {
    paying.value = false;
  }
}

function resetOrder() {
  editingKey.value = null;
  dupPrompt.value = null;
  voidOpen.value = false;
  voiding.value = false;
  voidError.value = "";
  voidDoneMsg.value = "";
  unweighedNames.value = [];
  mixedWeight.value = "";
  mixedGross.value = "";
  mixedDiscount.value = "";
  mixedRemark.value = "";
  mixedIdemKey.value = newIdemKey();
  bill.value = [];
  paid.value = null;
  qty.value = "";
  priceEdit.value = "";
  discountText.value = "";
  remarkText.value = "";
  walkinPhone.value = "";
  walkinName.value = "";
  payMethod.value = "wechat_transfer";
  msg.value = "";
  completingOrder.value = null;
  billLocked.value = false;
  mobileBillOpen.value = false;
  idempotencyKey.value = newIdemKey();
}

function clearLinkedOrder() {
  orderPickerOpen.value = false;
  resetOrder();
  void router.push({ path: "/desk" });
}

function linkOrder(id: number) {
  orderPickerOpen.value = false;
  void router.push({ path: "/desk", query: { order: String(id) } });
}

async function copyText(text: string) {
  try {
    await navigator.clipboard?.writeText(text);
    noticeCopied.value = true;
    setTimeout(() => { noticeCopied.value = false; }, 2200);
  } catch {
    /* 剪贴板不可用时不报错 */
  }
}

async function loadOrder(orderId: number) {
  try {
    const order = await fetchAdminOrder(orderId);
    if (routeOrderId.value !== orderId) return;
    completingOrder.value = {
      id: order.id,
      orderNo: order.order_no,
      type: order.type,
      contactName: order.contact_name || "",
      contactPhone: order.contact_phone || "",
      address: order.address || "",
      remark: order.remark || "",
      verifyCode: order.verify_code || "",
    };
    unweighedNames.value = order.items
      .filter((it) => it.pricing_type !== "unit" && it.weight === null)
      .map((it) => it.category_name);
    bill.value = order.items
      .filter((it) => it.pricing_type === "unit" || it.weight !== null)
      .map((it) => {
      const listItem = priceItems.value.find((p) => p.category_id === it.category_id);
      const q = it.pricing_type === "unit" ? (it.quantity ?? 0) : Number(it.weight);
      const price = listItem ? Number(listItem.unit_price) : Number(it.unit_price);
      return {
        key: ++lineKey,
        category_id: it.category_id,
        name: it.category_name,
        qty: q,
        unit: it.unit,
        pricingType: it.pricing_type,
        price: price.toFixed(2),
        amount: (lineCents(price, q) / 100).toFixed(2),
        edited: !listItem,
      };
    });
  } catch {
    completingOrder.value = null;
    bill.value = [];
    msgKind.value = "err";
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
  fetchSite().then((s) => { siteInfo.value = { name: s.name, addr: s.addr, phone: s.phone }; }).catch(() => {});
  fetchBoard()
    .then((b) => { boardOrders.value = [...(b.pending ?? []), ...(b.accepted ?? [])]; })
    .catch(() => {});
  try {
    const today = await fetchTodayPrices();
    priceItems.value = today.items;
    if (today.items.length > 0) selected.value = today.items[0];
  } catch {
    msgKind.value = "err";
    msg.value = "加载失败，请刷新重试";
    return;
  }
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
  <div class="desk-root">
    <!-- 桌面三栏（≥769px） -->
    <template v-if="!isMobile">
    <div class="desk-page desk-desktop">
      <div class="d-topbar desk-topbar">
        <div class="topbar-summary">{{ topSub }}</div>
        <div class="topbar-right">
          <div class="mode-seg" role="group" aria-label="称重模式">
            <button type="button" class="mode-btn" :class="{ on: mode === 'category' }" :aria-pressed="mode === 'category'" :disabled="editLocked" @click="switchMode('category')">按品类称重</button>
            <button type="button" class="mode-btn" :class="{ on: mode === 'mixed' }" :aria-pressed="mode === 'mixed'" :disabled="editLocked" @click="switchMode('mixed')">混装一口价</button>
          </div>
        </div>
      </div>

      <div v-if="mode === 'category'" class="cols desk-workspace">
        <!-- 左：品类 -->
        <div class="cat-col d-card">
          <div class="col-head">选品分类</div>
          <div class="cat-search-wrap u-input">
            <input v-model="catQuery" class="cat-search" type="text" placeholder="搜索品类或大类" aria-label="搜索品类或大类" />
          </div>
          <div class="cat-list-wrap">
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
                <span class="cat-item-price">¥{{ fmt(it.unit_price) }}/{{ it.unit }}</span>
              </button>
            </div>
          </div>
        </div>

        <!-- 右：上方称重与客户卡并排，下方明细与结算两栏 -->
        <div class="desk-side">
          <div class="desk-side-top">
          <div class="weigh-col d-card">
          <div class="sel-head-row">
            <div class="sel-title-wrap">
              <span class="sel-title">{{ selected?.category_name ?? "—" }}</span>
              <span class="u-badge u-badge-pine sel-badge">{{ isPiece ? "按件计" : "按重计" }} · {{ selected?.unit ?? "kg" }}</span>
            </div>
            <span class="sel-today-price">今日单价 ¥{{ selected ? fmt(selected.unit_price) : "0.00" }}/{{ selected?.unit ?? "" }}</span>
          </div>
          <div class="big-input-box">
            <div class="big-input-tip-row">
              <span>{{ isPiece ? "数量" : "实称重量" }}</span>
              <span class="input-enter-tip">Enter 加入明细</span>
            </div>
            <div class="big-input-row">
              <input
                ref="qtyInput"
                v-model="qty"
                class="big-input"
                type="text"
                inputmode="decimal"
                placeholder="0"
                aria-label="称重重量"
                :disabled="editLocked"
                @keydown.enter="addLine"
              />
              <span class="big-unit">{{ selected?.unit ?? "kg" }}</span>
            </div>
          </div>
          <div class="step-price-row">
            <div class="step-row">
              <template v-if="isPiece">
                <button type="button" class="step-btn d-btn d-btn-o" :disabled="editLocked" @click="applyStep(-1)">-1</button>
                <button type="button" class="step-btn d-btn d-btn-o" :disabled="editLocked" @click="applyStep(1)">+1</button>
              </template>
              <template v-else>
                <button type="button" class="step-btn d-btn d-btn-o" :disabled="editLocked" @click="applyStep(-1)">-1</button>
                <button type="button" class="step-btn d-btn d-btn-o" :disabled="editLocked" @click="applyStep(-0.5)">-0.5</button>
                <button type="button" class="step-btn d-btn d-btn-o" :disabled="editLocked" @click="applyStep(0.5)">+0.5</button>
                <button type="button" class="step-btn d-btn d-btn-o" :disabled="editLocked" @click="applyStep(1)">+1</button>
              </template>
            </div>
            <div class="price-row price-inline">
              <span>单价 ¥</span>
              <input v-model="priceEdit" class="price-input" type="text" inputmode="decimal" :placeholder="selected ? fmt(selected.unit_price) : ''" aria-label="手改单价" :disabled="editLocked" @keydown.enter="addLine" />
            </div>
          </div>
          <div class="amount-action-row">
            <div class="amount-block">
              <div class="amount-label">本行金额</div>
              <div class="amount">¥{{ lineAmount }}</div>
            </div>
            <button class="add-btn d-btn d-btn-p" :disabled="editLocked || !selected" @click="addLine">加入明细</button>
          </div>
          <DupBar
            v-if="dupPrompt && dupExisting"
            :name="dupExisting.name"
            :unit="dupExisting.unit"
            :old-qty="dupExisting.qty"
            :new-qty="dupPrompt.newQty"
            @accumulate="resolveDuplicate('accumulate')"
            @overwrite="resolveDuplicate('overwrite')"
            @cancel="cancelDuplicate"
          />
          <div v-if="msg" class="desk-msg u-banner-err" role="alert">{{ msg }}</div>
        </div>

          <div class="cust-card d-card">
            <div class="cust-head">
              <span class="col-head-sm">客户信息</span>
              <button type="button" class="order-pick-btn d-btn d-btn-o" aria-haspopup="listbox" :aria-expanded="orderPickerOpen" :disabled="editLocked" @click="orderPickerOpen = !orderPickerOpen">
                {{ completingOrder ? "换关联单" : "关联待办单" }}
              </button>
            </div>
            <ul v-if="orderPickerOpen" class="order-listbox" role="listbox" aria-label="关联待办订单">
              <li role="option" aria-selected="false" @click="clearLinkedOrder">
                <button type="button" class="opt-btn" tabindex="-1">不关联预约单（散客直接称重）</button>
              </li>
              <li v-for="o in pendingLinkOptions" :key="o.id" role="option" :aria-selected="completingOrder?.id === o.id" @click="linkOrder(o.id)">
                <button type="button" class="opt-btn" tabindex="-1">
                  <span>{{ o.order_no }}</span>
                  <span class="opt-sub">{{ o.summary }}</span>
                </button>
              </li>
              <li v-if="pendingLinkOptions.length === 0" class="opt-empty">当前没有待处理预约单</li>
            </ul>

            <template v-if="completingOrder">
              <div class="cust-line1">
                <strong>{{ completingOrder.contactName || "未留称呼" }}</strong>
                <span class="u-badge u-badge-pine">{{ completingOrder.type === "pickup" ? "上门收" : "送到站" }}</span>
              </div>
              <div v-if="completingOrder.contactPhone" class="cust-phone-row">
                <span class="cust-phone">{{ fmtPhone(completingOrder.contactPhone) }}</span>
                <button type="button" class="mini-copy" aria-label="复制客户电话" @click="copyText(completingOrder!.contactPhone)">复制</button>
              </div>
              <div v-if="completingOrder.verifyCode" class="cust-code">核销码 <b>{{ completingOrder.verifyCode }}</b></div>
              <div v-if="completingOrder.address" class="cust-addr">{{ completingOrder.address }}</div>
              <div v-if="completingOrder.remark" class="u-remind cust-remark">备注：{{ completingOrder.remark }}</div>
              <div class="cust-order-no">关联单号 {{ completingOrder.orderNo }}</div>
              <div v-if="unweighedNames.length" class="u-remind cust-remark">待实称：{{ unweighedNames.join("、") }}</div>
            </template>
            <template v-else>
              <div class="walkin-body">
                <div class="walkin-hint">散客现场称重</div>
                <div class="walkin-inputs">
                  <input v-model="walkinName" class="walkin-name u-plain-input" type="text" placeholder="客户称呼（选填）" aria-label="散客称呼" :disabled="editLocked" />
                  <input v-model="walkinPhone" class="walkin-phone u-plain-input" type="text" inputmode="numeric" placeholder="手机号（选填，11 位）" aria-label="散客手机号" :disabled="editLocked" />
                </div>
              </div>
            </template>
            <div v-if="noticeCopied" class="copy-tip" role="status">已复制手机号</div>
          </div>
          </div>

          <div class="bill-card d-card">
            <div class="col-head">本单明细</div>

            <div v-if="paid" class="paid-box">
              <div class="paid-head">
                <span class="paid-title">{{ paid.isCredit ? "已挂账（赊账未付）" : "已付款给居民" }}</span>
                <span class="u-badge" :class="paid.isCredit ? 'u-badge-ochre' : 'u-badge-solid'">{{ paid.isCredit ? "欠款" : "已入账" }}</span>
              </div>
              <div class="paid-detail">
                单号 {{ paid.orderNo }}<br />
                原价 ¥{{ fmt2(paid.grossText) }}<br />
                <template v-if="Number(paid.discountText) > 0">抹零优惠 -¥{{ fmt2(paid.discountText) }}<br /></template>
                <template v-if="paid.remark">议价说明：{{ paid.remark }}<br /></template>
                {{ paid.isCredit ? '挂账' : '实付' }} <span class="paid-amt">¥ {{ fmt(paid.amount) }}</span>（{{ paid.methodText }}）
              </div>
              <div class="paid-actions">
                <button type="button" class="d-btn d-btn-p print-btn" @click="printReceipt">
                  <UiIcon name="printer" :size="16" /> 打印 80mm 小票
                </button>
                <button class="again-btn d-btn d-btn-o" @click="resetOrder">再开一单</button>
              </div>
              <div class="receipt-preview">
                <ReceiptPaper
                  :shop-name="siteInfo?.name || '仓笑'"
                  :order-no="paid.orderNo"
                  :date-text="paid.dateText"
                  :verify-code="paid.verifyCode"
                  :addr="siteInfo?.addr || ''"
                  :phone="siteInfo?.phone || ''"
                  :lines="paid.lines"
                  :gross-text="paid.grossText"
                  :discount-text="paid.discountText"
                  :amount-text="paid.amount"
                  :method-text="paid.methodText"
                  :is-credit="paid.isCredit"
                />
              </div>
              <div v-if="paid.settlementId" class="void-entry">
                <button v-if="!voidOpen" type="button" class="void-open-btn" :disabled="voiding" @click="voidOpen = true; voidError = ''">红冲此单</button>
                <VoidPanel v-else :busy="voiding" :error="voidError" @submit="onVoidSubmit" @cancel="voidOpen = false; voidError = ''" />
              </div>
            </div>

            <div v-else class="bill-main-grid">
            <div class="bill-left">
              <div v-if="voidDoneMsg" class="void-done-tip u-banner-ok" role="status">{{ voidDoneMsg }}</div>
              <div class="bill-list-wrap">
                <div v-if="bill.length === 0" class="bill-empty">还没有明细 — 称重后点「加入明细」</div>
                <div v-if="billLocked" class="locked-note">
                  结算结果未明，账单已锁定 — 请勿改单。点「确认付款」原样重试（安全，不会重复入账），或「再开一单」放弃本单。
                </div>
                <div v-for="l in bill" :key="l.key" class="bill-row">
                  <button type="button" class="bill-edit" :disabled="editLocked" title="点击回填称重栏修正" @click="editLine(l)">
                    <span class="bill-name">{{ l.name }}</span>
                    <span class="bill-qty">{{ l.qty }}{{ l.unit }} × ¥{{ fmtPrice(l.price) }}</span>
                    <span class="bill-amt">¥{{ fmt(l.amount) }}</span>
                  </button>
                  <button class="bill-del" type="button" title="删除此行" :disabled="editLocked" @click="removeLine(l.key)">×</button>
                </div>
              </div>
            </div>

            <div class="bill-pay-panel">
              <div class="disc-box disc-blk">
                <div class="disc-head-row">
                  <span class="field-label">抹零金额</span>
                  <div class="disc-chips">
                    <button type="button" class="d-chip u-chip" :disabled="editLocked || bill.length === 0" @click="setDiscountChip('integer')">抹到整元</button>
                    <button type="button" class="d-chip u-chip" :disabled="editLocked || bill.length === 0" @click="setDiscountChip('0.5')">减 ¥0.5</button>
                    <button type="button" class="d-chip u-chip" :disabled="editLocked || bill.length === 0" @click="setDiscountChip('1')">减 ¥1</button>
                  </div>
                </div>
                <div class="disc-input-row">
                  <span>优惠 ¥</span>
                  <input
                    :value="discountText"
                    class="discount-input u-plain-input"
                    type="text"
                    inputmode="decimal"
                    placeholder="0.00"
                    aria-label="抹零优惠金额"
                    :disabled="editLocked"
                    @input="moneyInput($event, (v) => (discountText = v))"
                    @blur="moneyBlur($event, (v) => (discountText = v))"
                  />
                </div>
              </div>
              <div class="remark-blk">
                <div class="disc-head-row">
                  <span class="field-label">议价说明</span>
                  <div class="remark-chips">
                    <button
                      v-for="rc in REMARK_REASONS"
                      :key="rc"
                      type="button"
                      class="u-chip remark-chip"
                      :class="{ 'chip-on': remarkText.includes(rc) }"
                      :disabled="editLocked || bill.length === 0"
                      @click="toggleRemarkChip(rc)"
                    >{{ rc }}</button>
                  </div>
                </div>
                <input v-model="remarkText" class="remark-input u-plain-input" type="text" maxlength="200" placeholder="选填，不改金额" aria-label="议价说明" :disabled="editLocked" />
              </div>
              <div class="total-blk">
                <div class="total-break">
                  <div class="tb-row"><span>原价合计</span><span>¥ {{ total }}</span></div>
                  <div v-if="Number(discountText || 0) > 0" class="tb-row disc"><span>抹零优惠</span><span>-¥{{ amounts.discountText }}</span></div>
                </div>
                <div class="total-row">
                  <span class="total-label">实付</span>
                  <span class="total-num">¥ {{ amounts.netText }}</span>
                </div>
              </div>

              <div class="method-blk">
                <div class="field-label">结算方式</div>
              <div class="radio-row" :class="{ 'radio-row-locked': editLocked }">
                <button type="button" class="radio-item" :disabled="editLocked" @click="!editLocked && (payMethod = 'wechat_transfer')">
                  <span class="rdot" :class="{ on: payMethod === 'wechat_transfer' }"></span>
                  微信转账
                </button>
                <button type="button" class="radio-item" :disabled="editLocked" @click="!editLocked && (payMethod = 'cash')">
                  <span class="rdot" :class="{ on: payMethod === 'cash' }"></span>
                  现金
                </button>
                <button type="button" class="radio-item" :disabled="editLocked" :class="{ 'radio-on': payMethod === 'credit' }" @click="!editLocked && (payMethod = 'credit')">
                  <span class="rdot" :class="{ on: payMethod === 'credit' }"></span>
                  赊账挂账
                </button>
                </div>
              </div>

              <button class="pay-btn d-btn d-btn-p" :disabled="bill.length === 0 || paying" @click="confirmPay">
                {{ paying ? "入账中…" : (payMethod === 'credit' ? '确认赊账挂账' : '确认付款') }}
              </button>
              <div v-if="paying" class="pay-progress"><div class="pay-progress-bar"></div></div>
            </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 桌面混装一口价模式 -->
    <div v-if="!isMobile && mode === 'mixed'" class="mixed-desktop">
      <div class="cols mixed-cols">
        <div class="mixed-main-card d-card">
          <div class="col-head-row">
            <span class="col-head">混装统货 · 一口价收购</span>
            <span class="u-badge u-badge-pine">先挂混装暂存 · 库存页拆包</span>
          </div>
          <div class="mixed-inputs-grid">
            <div class="mixed-field-card">
              <div class="field-label">① 混装总重量（kg）</div>
              <input v-model="mixedWeight" class="mixed-big-input" type="text" inputmode="decimal" placeholder="0.00" aria-label="混装总重量" :disabled="editLocked" />
              <div class="step-row">
                <button type="button" class="step-btn d-btn d-btn-o" :disabled="editLocked" @click="stepMixedWeight(-1)">-1</button>
                <button type="button" class="step-btn d-btn d-btn-o" :disabled="editLocked" @click="stepMixedWeight(-0.1)">-0.1</button>
                <button type="button" class="step-btn d-btn d-btn-o" :disabled="editLocked" @click="stepMixedWeight(0.1)">+0.1</button>
                <button type="button" class="step-btn d-btn d-btn-o" :disabled="editLocked" @click="stepMixedWeight(1)">+1</button>
              </div>
            </div>
            <div class="mixed-field-card">
              <div class="field-label">② 现场谈定一口价（元）</div>
              <input v-model="mixedGross" class="mixed-big-input" type="text" inputmode="decimal" placeholder="0.00" aria-label="混装一口价金额" :disabled="editLocked" />
              <div class="step-row">
                <button v-for="p in ['50', '80', '100', '150']" :key="p" type="button" class="u-chip" :disabled="editLocked" @click="mixedGross = p">¥{{ p }}</button>
              </div>
            </div>
          </div>
          <div class="ref-price-bar" v-if="mixedHasInput">
            系统参考均价（仅展示，不反算乘法）：¥{{ mixedAmounts.grossText }} ÷ {{ mixedWeight }} kg ≈ <strong>¥{{ mixedAmounts.refPriceText }}/kg</strong>
          </div>
          <div v-if="msg" class="desk-msg u-banner-err" role="alert">{{ msg }}</div>
        </div>

        <div class="bill-col">
          <div class="bill-card d-card">
            <div class="col-head">本单明细（混装）</div>
            <div v-if="paid" class="paid-box">
              <div class="paid-head">
                <span class="paid-title">{{ paid.isCredit ? "已挂账（赊账未付）" : "已付款给居民" }}</span>
                <span class="u-badge" :class="paid.isCredit ? 'u-badge-ochre' : 'u-badge-solid'">{{ paid.isCredit ? "欠款" : "已入账" }}</span>
              </div>
              <div class="paid-detail">
                批次号 {{ paid.orderNo }}<br />
                一口价原价 ¥{{ fmt2(paid.grossText) }}<br />
                <template v-if="Number(paid.discountText) > 0">抹零优惠 -¥{{ fmt2(paid.discountText) }}<br /></template>
                {{ paid.isCredit ? '挂账' : '实付' }} <span class="paid-amt">¥ {{ fmt(paid.amount) }}</span>（{{ paid.methodText }}）
              </div>
              <div class="paid-actions">
                <button type="button" class="d-btn d-btn-p print-btn" @click="printReceipt">
                  <UiIcon name="printer" :size="16" /> 打印 80mm 小票
                </button>
                <button class="again-btn d-btn d-btn-o" @click="resetOrder">再开一单</button>
              </div>
              <div class="receipt-preview">
                <ReceiptPaper
                  :shop-name="siteInfo?.name || '仓笑'"
                  :order-no="paid.orderNo"
                  :date-text="paid.dateText"
                  :addr="siteInfo?.addr || ''"
                  :phone="siteInfo?.phone || ''"
                  :lines="paid.lines"
                  :gross-text="paid.grossText"
                  :discount-text="paid.discountText"
                  :amount-text="paid.amount"
                  :method-text="paid.methodText"
                  :is-credit="paid.isCredit"
                />
              </div>
            </div>
            <template v-else>
              <div v-if="!mixedHasInput" class="mix-bill-hint">输入总重与一口价后自动计算明细与参考均价</div>
              <div v-else class="mix-bill-preview">
                <div class="bill-row"><span>混装统货（待分拣）</span><span class="bill-amt">¥{{ mixedAmounts.grossText }}</span></div>
                <div class="d-sub">总重 {{ mixedWeight }} kg · 参考均价约 ¥{{ mixedAmounts.refPriceText }}/kg</div>
              </div>
              <div class="disc-box">
                <div class="field-label">抹零金额</div>
                <div class="disc-chips">
                  <button type="button" class="u-chip" :disabled="editLocked" @click="setMixedDiscount('integer')">抹到整元</button>
                  <button type="button" class="u-chip" :disabled="editLocked" @click="setMixedDiscount('0.5')">减 ¥0.5</button>
                  <button type="button" class="u-chip" :disabled="editLocked" @click="setMixedDiscount('1')">减 ¥1</button>
                </div>
                <div class="disc-input-row">
                  <span>优惠 ¥</span>
                  <input
                    :value="mixedDiscount"
                    class="discount-input u-plain-input"
                    type="text"
                    inputmode="decimal"
                    placeholder="0.00"
                    aria-label="混装抹零优惠"
                    :disabled="editLocked"
                    @input="moneyInput($event, (v) => (mixedDiscount = v))"
                    @blur="moneyBlur($event, (v) => (mixedDiscount = v))"
                  />
                </div>
              </div>
              <div class="walkin-inputs mixed-cust-inputs">
                <input v-model="walkinName" class="walkin-name u-plain-input" type="text" placeholder="客户称呼（选填）" aria-label="混装客户称呼" :disabled="editLocked" />
                <input v-model="walkinPhone" class="walkin-phone u-plain-input" type="text" inputmode="numeric" placeholder="手机号（赊账必填）" aria-label="混装客户手机号" :disabled="editLocked" />
              </div>
              <div class="total-row">
                <span class="total-label">{{ payMethod === 'credit' ? '挂账' : '实付' }}</span>
                <span class="total-num">¥ {{ mixedAmounts.netText }}</span>
              </div>
              <div class="field-label">结算方式</div>
              <div class="radio-row">
                <button type="button" class="radio-item" :disabled="editLocked" @click="payMethod = 'wechat_transfer'"><span class="rdot" :class="{ on: payMethod === 'wechat_transfer' }"></span>微信转账</button>
                <button type="button" class="radio-item" :disabled="editLocked" @click="payMethod = 'cash'"><span class="rdot" :class="{ on: payMethod === 'cash' }"></span>现金</button>
                <button type="button" class="radio-item" :disabled="editLocked" @click="payMethod = 'credit'"><span class="rdot" :class="{ on: payMethod === 'credit' }"></span>赊账挂账</button>
              </div>
              <button class="pay-btn d-btn d-btn-p" :disabled="paying || !mixedHasInput" @click="confirmMixed">
                {{ paying ? "入账中…" : (payMethod === 'credit' ? '确认挂账并入混装批次' : '确认付款并入混装批次') }}
              </button>
              <div v-if="msg" class="desk-msg u-banner-err" role="alert">{{ msg }}</div>
            </template>

            <div class="summary">
              <span>今日摘要：已付 <span class="summary-num">{{ summary?.count ?? 0 }}</span> 单</span>
              <span>已付 <span class="summary-num">¥ {{ fmt(summary?.total ?? "0") }}</span></span>
            </div>
          </div>
        </div>
      </div>
    </div>

    </template>

    <!-- 手机专用单流布局（≤768px） -->
    <div v-else class="desk-mobile">
      <div class="mob-head">
        <div class="d-sub">今日已付 {{ summary?.count ?? 0 }} 单 · ¥{{ fmt(summary?.total ?? "0") }}</div>
        <div class="mode-seg mob-mode-seg" role="group" aria-label="称重模式">
          <button type="button" class="mode-btn" :class="{ on: mode === 'category' }" :aria-pressed="mode === 'category'" :disabled="editLocked" @click="switchMode('category')">按品类称重</button>
          <button type="button" class="mode-btn" :class="{ on: mode === 'mixed' }" :aria-pressed="mode === 'mixed'" :disabled="editLocked" @click="switchMode('mixed')">混装一口价</button>
        </div>
      </div>

      <template v-if="mode === 'category'">
      <div class="mob-cat-panel d-card">
        <div class="u-input mob-search">
          <input v-model="catQuery" class="cat-search" type="text" placeholder="搜索品类或大类" aria-label="搜索品类或大类" />
        </div>
        <div class="mob-group-chips" role="group" aria-label="品类大类">
          <button type="button" class="u-chip" :class="{ on: activeGroup === '全部' }" @click="activeGroup = '全部'">全部</button>
          <button v-for="g in groups" :key="g.name" type="button" class="u-chip" :class="{ on: activeGroup === g.name }" @click="activeGroup = g.name">{{ g.name }}</button>
        </div>
        <div class="mob-cat-scroll">
          <button
            v-for="it in filteredGroups.flatMap(g => g.items)"
            :key="it.category_id"
            type="button"
            class="u-chip mob-cat-chip"
            :class="{ on: selected?.category_id === it.category_id }"
            :disabled="editLocked"
            @click="pick(it)"
          >
            {{ it.category_name }} ¥{{ fmt(it.unit_price) }}
          </button>
        </div>
        <div v-if="filteredGroups.length === 0" class="cat-empty">无匹配品类</div>
      </div>

      <div class="mob-weigh d-card">
        <div class="sel-name">{{ selected?.category_name ?? "—" }}（{{ isPiece ? "按件计" : "按重计" }}）</div>
        <div class="big-input-row">
          <input
            ref="qtyInput"
            v-model="qty"
            class="big-input"
            type="text"
            inputmode="decimal"
            placeholder="0"
            aria-label="称重重量"
            :disabled="editLocked"
            @keydown.enter="addLine"
          />
          <span class="big-unit">{{ selected?.unit ?? "kg" }}</span>
        </div>
        <div class="step-row">
          <button v-if="isPiece" type="button" class="step-btn d-btn d-btn-o" :disabled="editLocked" @click="applyStep(1)">+1</button>
          <template v-else>
            <button type="button" class="step-btn d-btn d-btn-o" :disabled="editLocked" @click="applyStep(-0.5)">-0.5</button>
            <button type="button" class="step-btn d-btn d-btn-o" :disabled="editLocked" @click="applyStep(0.5)">+0.5</button>
          </template>
          <span class="mob-line-amt">本行 ¥{{ lineAmount }}</span>
        </div>
        <div class="price-row">
          <span>单价 ¥</span>
          <input v-model="priceEdit" class="price-input" type="text" inputmode="decimal" :placeholder="selected ? fmt(selected.unit_price) : ''" aria-label="手改单价" :disabled="editLocked" />
        </div>
        <button class="add-btn d-btn d-btn-o" :disabled="editLocked || !selected" @click="addLine">加入明细</button>
        <DupBar
          v-if="dupPrompt && dupExisting"
          :name="dupExisting.name"
          :unit="dupExisting.unit"
          :old-qty="dupExisting.qty"
          :new-qty="dupPrompt.newQty"
          @accumulate="resolveDuplicate('accumulate')"
          @overwrite="resolveDuplicate('overwrite')"
          @cancel="cancelDuplicate"
        />
        <div v-if="msg" class="desk-msg u-banner-err" role="alert">{{ msg }}</div>
      </div>

      <div v-if="completingOrder" class="mob-cust d-card">
        <div class="cust-line1"><strong>{{ completingOrder.contactName || "未留称呼" }}</strong><span v-if="completingOrder.verifyCode" class="u-badge u-badge-pine">码 {{ completingOrder.verifyCode }}</span></div>
        <div v-if="completingOrder.contactPhone" class="cust-phone">{{ fmtPhone(completingOrder.contactPhone) }}</div>
        <div v-if="completingOrder.address" class="cust-addr">{{ completingOrder.address }}</div>
        <div v-if="completingOrder.remark" class="u-remind cust-remark">备注：{{ completingOrder.remark }}</div>
      </div>
      </template>

      <div v-else class="mixed-mob d-card">
        <div class="col-head">混装统货 · 一口价</div>
        <div class="mixed-guide-card">
          <div class="mixed-guide-steps">
            <span><b>①</b> 称整包总重</span>
            <span><b>②</b> 谈定一口价</span>
            <span><b>③</b> 确认付款入账</span>
          </div>
          <div class="mixed-guide-note">入账后请到「库存 → 混装批次」按实际品类拆包分拣，库存总重保持不变</div>
        </div>
        <div class="field-label">混装总重量（kg）</div>
        <input v-model="mixedWeight" class="mixed-big-input" type="text" inputmode="decimal" placeholder="0.00" aria-label="混装总重量" :disabled="editLocked" />
        <div class="step-row">
          <button type="button" class="step-btn d-btn d-btn-o" :disabled="editLocked" @click="stepMixedWeight(-0.5)">-0.5</button>
          <button type="button" class="step-btn d-btn d-btn-o" :disabled="editLocked" @click="stepMixedWeight(0.5)">+0.5</button>
        </div>
        <div class="field-label">谈定一口价（元）</div>
        <input v-model="mixedGross" class="mixed-big-input" type="text" inputmode="decimal" placeholder="0.00" aria-label="混装一口价金额" :disabled="editLocked" />
        <div v-if="!mixedHasInput" class="mix-bill-hint">输入总重与一口价后自动计算明细与参考均价</div>
        <div v-else class="ref-price-bar">参考均价（仅展示）≈ ¥{{ mixedAmounts.refPriceText }}/kg</div>
        <div class="disc-input-row"><span>优惠 ¥</span><input
          :value="mixedDiscount"
          class="discount-input u-plain-input"
          type="text"
          inputmode="decimal"
          placeholder="0.00"
          aria-label="混装抹零优惠"
          :disabled="editLocked"
          @input="moneyInput($event, (v) => (mixedDiscount = v))"
          @blur="moneyBlur($event, (v) => (mixedDiscount = v))"
        /></div>
        <div class="walkin-inputs mixed-cust-inputs">
          <input v-model="walkinName" class="walkin-name u-plain-input" type="text" placeholder="客户称呼（选填）" aria-label="混装客户称呼" :disabled="editLocked" />
          <input v-model="walkinPhone" class="walkin-phone u-plain-input" type="text" inputmode="numeric" placeholder="手机号（赊账必填）" aria-label="混装客户手机号" :disabled="editLocked" />
        </div>
        <div class="radio-row">
          <button type="button" class="radio-item" :disabled="editLocked" @click="payMethod = 'wechat_transfer'"><span class="rdot" :class="{ on: payMethod === 'wechat_transfer' }"></span>微信转账</button>
          <button type="button" class="radio-item" :disabled="editLocked" @click="payMethod = 'cash'"><span class="rdot" :class="{ on: payMethod === 'cash' }"></span>现金</button>
          <button type="button" class="radio-item" :disabled="editLocked" @click="payMethod = 'credit'"><span class="rdot" :class="{ on: payMethod === 'credit' }"></span>赊账挂账</button>
        </div>
        <div v-if="msg" class="desk-msg u-banner-err" role="alert">{{ msg }}</div>
      </div>

      <div v-if="paid" class="mob-cust d-card paid-box">
        <div class="paid-head">
          <span class="paid-title">{{ paid.isCredit ? "已挂账（赊账未付）" : "已付款给居民" }}</span>
          <span class="u-badge" :class="paid.isCredit ? 'u-badge-ochre' : 'u-badge-solid'">{{ paid.isCredit ? "欠款" : "已入账" }}</span>
        </div>
        <div class="paid-detail">单号 {{ paid.orderNo }} · {{ paid.isCredit ? "挂账" : "实付" }} ¥{{ fmt(paid.amount) }}（{{ paid.methodText }}）</div>
        <button type="button" class="d-btn d-btn-p print-btn" @click="printReceipt"><UiIcon name="printer" :size="16" /> 打印 80mm 小票</button>
        <div class="receipt-preview">
          <ReceiptPaper
            :shop-name="siteInfo?.name || '仓笑'"
            :order-no="paid.orderNo"
            :date-text="paid.dateText"
            :verify-code="paid.verifyCode"
            :addr="siteInfo?.addr || ''"
            :phone="siteInfo?.phone || ''"
            :lines="paid.lines"
            :gross-text="paid.grossText"
            :discount-text="paid.discountText"
            :amount-text="paid.amount"
            :method-text="paid.methodText"
            :is-credit="paid.isCredit"
          />
        </div>
        <div v-if="paid.settlementId" class="void-entry">
          <button v-if="!voidOpen" type="button" class="void-open-btn" :disabled="voiding" @click="voidOpen = true; voidError = ''">红冲此单</button>
          <VoidPanel v-else :busy="voiding" :error="voidError" @submit="onVoidSubmit" @cancel="voidOpen = false; voidError = ''" />
        </div>
      </div>

      <div v-if="mobileBillOpen" class="mob-bill-sheet d-card">
        <div class="col-head">本单明细与抹零</div>
        <div v-if="bill.length === 0" class="bill-empty">还没有明细</div>
        <div v-if="billLocked" class="locked-note">账单已锁定，请原样重试或再开一单</div>
        <div v-for="l in bill" :key="l.key" class="bill-row">
          <button type="button" class="bill-edit" :disabled="editLocked" @click="editLine(l)">
            <span class="bill-name">{{ l.name }}</span>
            <span class="bill-qty">{{ l.qty }}{{ l.unit }} × ¥{{ fmtPrice(l.price) }}</span>
            <span class="bill-amt">¥{{ fmt(l.amount) }}</span>
          </button>
          <button class="bill-del" type="button" title="删除此行" :disabled="editLocked" @click="removeLine(l.key)">×</button>
        </div>
        <div class="disc-box">
          <div class="disc-chips">
            <button type="button" class="d-chip u-chip" :disabled="editLocked || bill.length === 0" @click="setDiscountChip('integer')">抹到整元</button>
            <button type="button" class="d-chip u-chip" :disabled="editLocked || bill.length === 0" @click="setDiscountChip('0.5')">减 ¥0.5</button>
            <button type="button" class="d-chip u-chip" :disabled="editLocked || bill.length === 0" @click="setDiscountChip('1')">减 ¥1</button>
          </div>
          <div class="disc-input-row">
            <span>优惠 ¥</span>
            <input
              :value="discountText"
              class="discount-input u-plain-input"
              type="text"
              inputmode="decimal"
              placeholder="0.00"
              aria-label="抹零优惠金额"
              :disabled="editLocked"
              @input="moneyInput($event, (v) => (discountText = v))"
              @blur="moneyBlur($event, (v) => (discountText = v))"
            />
          </div>
          <div class="remark-chips">
            <button
              v-for="rc in REMARK_REASONS"
              :key="rc"
              type="button"
              class="u-chip remark-chip"
              :class="{ 'chip-on': remarkText.includes(rc) }"
              :disabled="editLocked || bill.length === 0"
              @click="toggleRemarkChip(rc)"
            >{{ rc }}</button>
          </div>
          <input v-model="remarkText" class="remark-input u-plain-input" type="text" maxlength="200" placeholder="议价说明（选填）" aria-label="议价说明" :disabled="editLocked" />
        </div>
        <div class="field-label">结算方式</div>
        <div class="radio-row">
          <button type="button" class="radio-item" :disabled="editLocked" @click="!editLocked && (payMethod = 'wechat_transfer')"><span class="rdot" :class="{ on: payMethod === 'wechat_transfer' }"></span>微信转账</button>
          <button type="button" class="radio-item" :disabled="editLocked" @click="!editLocked && (payMethod = 'cash')"><span class="rdot" :class="{ on: payMethod === 'cash' }"></span>现金</button>
          <button type="button" class="radio-item" :disabled="editLocked" @click="!editLocked && (payMethod = 'credit')"><span class="rdot" :class="{ on: payMethod === 'credit' }"></span>赊账挂账</button>
        </div>
        <div v-if="Number(amounts.discountText) > 0" class="d-sub">原价 ¥{{ amounts.grossText }}，抹零优惠 -¥{{ amounts.discountText }}</div>
      </div>

      <div v-if="mode === 'category' && !completingOrder && !paid" class="mob-cust-edit d-card">
        <div class="col-head-sm">客户信息</div>
        <div class="walkin-inputs mob-walkin-inputs">
          <input v-model="walkinName" class="walkin-name u-plain-input" type="text" placeholder="客户称呼（选填）" aria-label="散客称呼" :disabled="editLocked" />
          <input v-model="walkinPhone" class="walkin-phone u-plain-input" type="text" inputmode="numeric" placeholder="手机号（赊账必填）" aria-label="散客手机号" :disabled="editLocked" />
        </div>
        <div v-if="payMethod === 'credit'" class="credit-phone-hint" role="status">赊账需填写客户手机号</div>
      </div>

      <div class="mob-pay-bar">
        <button v-if="mode === 'category'" type="button" class="mob-bill-toggle" :aria-expanded="mobileBillOpen" @click="mobileBillOpen = !mobileBillOpen">
          {{ paid ? (paid.isCredit ? '已挂账' : '已付款') : ('明细（' + bill.length + '）· 实付') }} <strong>¥{{ amounts.netText }}</strong>
        </button>
        <span v-else class="mob-bill-toggle">混装一口价 · 实付 <strong>¥{{ mixedAmounts.netText }}</strong></span>
        <button v-if="paid" type="button" class="d-btn d-btn-p mob-pay-btn" @click="resetOrder">再开一单</button>
        <button v-else-if="mode === 'category'" type="button" class="d-btn d-btn-p mob-pay-btn" :disabled="bill.length === 0 || paying" @click="confirmPay">
          {{ paying ? "入账中…" : (payMethod === 'credit' ? '确认挂账' : '确认付款') }}
        </button>
        <button v-else type="button" class="d-btn d-btn-p mob-pay-btn" :disabled="paying || !mixedHasInput" @click="confirmMixed">
          {{ paying ? "入账中…" : (payMethod === 'credit' ? '确认挂账' : '确认付款') }}
        </button>
      </div>
      <div class="mob-spacer"></div>
    </div>

    <!-- 打印专用 80mm 小票容器（屏幕隐藏，@media print 单独输出） -->
    <div v-if="paid" class="print-only-area" aria-hidden="true">
      <ReceiptPaper
        :shop-name="siteInfo?.name || '仓笑'"
        :order-no="paid.orderNo"
        :date-text="paid.dateText"
        :verify-code="paid.verifyCode"
        :addr="siteInfo?.addr || ''"
        :phone="siteInfo?.phone || ''"
        :lines="paid.lines"
        :gross-text="paid.grossText"
        :discount-text="paid.discountText"
        :amount-text="paid.amount"
        :method-text="paid.methodText"
        :is-credit="paid.isCredit"
      />
    </div>
  </div>
</template>

<style scoped>
.desk-root { background: var(--board); min-height: calc(100vh - 1px); }
.desk-page { padding-bottom: 28px; }
.desk-desktop { padding-bottom: 12px; }
.desk-topbar { margin-bottom: 12px; padding: 4px 24px; min-height: 44px; background: transparent; border-bottom: none; box-sizing: border-box; }
.topbar-summary { font-size: 13px; color: var(--ink-2); font-weight: 500; }

.cols { display: grid; gap: 16px; }
.desk-workspace { grid-template-columns: 360px minmax(0, 1fr); gap: 16px; padding: 0 24px; align-items: stretch; box-sizing: border-box; min-height: calc(100vh - 84px); }
.cat-col { padding: 14px; box-sizing: border-box; display: flex; flex-direction: column; }
.cat-col .col-head { margin-bottom: 10px; }
.cat-search-wrap { margin-bottom: 10px; }
.cat-list-wrap { flex: 1; display: flex; flex-direction: column; overflow: visible; }
.cat-list-wrap > div { flex: 1 1 auto; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); grid-template-rows: auto; column-gap: 8px; row-gap: 5px; grid-auto-rows: minmax(50px, 1fr); }
.cat-list-wrap .cat-item:nth-child(even):last-child { grid-column: 1 / -1; }
.cat-group-label { grid-column: 1 / -1; align-self: end; font-size: 12px; line-height: 16px; color: var(--ink-3); font-weight: 600; padding: 8px 2px 5px; }
.cat-list-wrap > div:first-child .cat-group-label { padding-top: 2px; }
.cat-item {
  display: flex; align-items: center; justify-content: space-between; gap: 4px;
  width: 100%; height: auto; min-height: 48px; padding: 0 12px; margin-bottom: 0;
  border: 1px solid var(--line); border-radius: 10px; background: var(--surface-soft);
  color: var(--ink); font-size: 14px; cursor: pointer; text-align: left; box-sizing: border-box;
}
.cat-item:hover:not(:disabled) { background: var(--surface-soft); border-color: var(--line); }
.cat-item-on { background: var(--pine-tint) !important; border-color: rgba(47, 93, 58, 0.35); color: var(--pine); font-weight: 600; }
.cat-item:disabled { opacity: 0.55; cursor: not-allowed; }
.cat-item-price { font-size: 12px; font-variant-numeric: tabular-nums; color: inherit; white-space: nowrap; }

.desk-side { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
.desk-side-top { display: grid; grid-template-columns: minmax(0, 1.18fr) minmax(0, 1fr); gap: 14px; align-items: stretch; flex: 1 0 auto; }
.desk-side > .bill-card { flex: 2 0 auto; display: flex; flex-direction: column; }
.desk-side > .bill-card > .bill-main-grid { flex: 1; }
.cat-col, .weigh-col, .bill-card, .cust-card { padding: 16px; box-sizing: border-box; }
.bill-col { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
.weigh-col { padding: 14px 16px; display: flex; flex-direction: column; }
.weigh-col .big-input-box { flex: 1; display: flex; flex-direction: column; justify-content: center; }
.weigh-col .big-input { font-size: 44px; line-height: 1.1; }
.weigh-col .amount { font-size: 34px; }
.weigh-col .amount-action-row { margin-top: 12px; padding-top: 10px; }
.bill-left { min-width: 0; display: flex; flex-direction: column; }
.bill-main-grid { display: grid; grid-template-columns: minmax(0, 1fr) 360px; gap: 18px; align-items: stretch; }
.bill-list-wrap { overflow: visible; flex: 1; display: flex; flex-direction: column; }
.bill-left .bill-empty { flex: 1; margin: 0; display: flex; align-items: center; justify-content: center; border: 1px dashed var(--line); border-radius: 10px; background: var(--surface-soft); color: var(--ink-2); font-size: 13px; min-height: 140px; }
.bill-pay-panel { background: var(--surface-soft); border: 1px solid var(--line-soft); border-radius: 12px; padding: 12px 14px; box-sizing: border-box; display: flex; flex-direction: column; justify-content: space-between; }
.bill-pay-panel .disc-box { margin: 0; padding: 0; border: none; }
.bill-pay-panel .field-label { margin-top: 0; }
.bill-pay-panel .disc-head-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
.bill-pay-panel .disc-chips { gap: 6px; }
.bill-pay-panel .disc-input-row { margin-top: 8px; }
.bill-pay-panel .remark-chips { margin-top: 0; gap: 6px; }
.bill-pay-panel .remark-input { margin-top: 8px; height: 34px; }
.bill-pay-panel .discount-input { height: 34px; }
.bill-pay-panel .total-blk { border-top: 1px solid var(--line); padding-top: 8px; }
.bill-pay-panel .total-break { margin-top: 0; padding-top: 0; }
.bill-pay-panel .total-row { padding: 4px 0 0; }
.bill-pay-panel .method-blk .radio-row { margin-top: 6px; gap: 6px; }
.bill-pay-panel .radio-item { min-height: 36px; padding: 0 10px; font-size: 13px; gap: 6px; }
.bill-pay-panel .pay-btn { margin-top: 0; width: 100%; min-height: 46px; }

.col-head { font-size: 15px; font-weight: 700; margin-bottom: 12px; color: var(--ink); }
.col-head-sm { font-size: 14px; font-weight: 700; color: var(--ink); }
.cat-search-wrap { width: 100%; box-sizing: border-box; }
.cat-search { font-size: 13px; }
.cat-empty { padding: 16px 0; font-size: 13px; color: var(--ink-3); }
.sel-name { font-size: 15px; font-weight: 600; color: var(--ink-2); }
.sel-head-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.sel-title-wrap { display: flex; align-items: center; gap: 8px; min-width: 0; flex-wrap: wrap; }
.sel-title { font-size: 18px; font-weight: 700; color: var(--ink); }
.sel-badge { font-size: 12px; font-weight: 500; }
.sel-today-price { font-size: 13px; color: var(--pine); font-weight: 600; font-variant-numeric: tabular-nums; }
.big-input-box {
  margin-top: 12px; border: 1px solid var(--line); border-radius: 12px;
  background: var(--surface-soft); padding: 10px 14px 6px;
}
.big-input-box:focus-within { background: #fff; border-color: var(--pine); box-shadow: 0 0 0 3px rgba(47, 93, 58, 0.12); }
.big-input-tip-row { display: flex; align-items: center; justify-content: space-between; font-size: 12px; color: var(--ink-3); }
.input-enter-tip { color: var(--pine); font-weight: 500; }
.big-input-row {
  display: flex; align-items: baseline; gap: 10px; margin-top: 2px;
}
.big-input {
  flex: 1; min-width: 0; border: none; background: transparent;
  font-family: var(--font-serif, "Noto Serif SC", serif);
  font-size: 48px; font-weight: 700; color: var(--ink); outline: none;
  font-variant-numeric: tabular-nums;
}
.big-unit { font-size: 17px; color: var(--ink-2); flex-shrink: 0; }
.step-price-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: 12px; flex-wrap: wrap; }
.step-row { display: flex; align-items: center; gap: 6px; margin-top: 0; flex-wrap: wrap; }
.step-btn { min-height: 36px; height: 36px; min-width: 46px; padding: 0 10px; }
.step-hint { font-size: 12px; color: var(--ink-3); }
.price-row { display: flex; align-items: center; gap: 6px; margin-top: 12px; font-size: 13px; color: var(--ink-2); flex-wrap: wrap; }
.price-inline { margin-top: 0; white-space: nowrap; }
.price-input {
  width: 84px; border: 1px solid var(--line); border-radius: 8px; background: #fff;
  font-size: 15px; color: var(--ink); text-align: center; padding: 6px 8px; outline: none;
}
.price-input:focus { border-color: var(--pine); }
.amount-action-row {
  display: flex; align-items: flex-end; justify-content: space-between; gap: 12px;
  margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--line-soft);
}
.amount-label { font-size: 12px; color: var(--ink-3); margin-top: 0; }
.amount { display: block; font-family: var(--font-serif, "Noto Serif SC", serif); font-size: 38px; font-weight: 700; color: var(--pine); line-height: 1.15; margin-top: 2px; font-variant-numeric: tabular-nums; }
.add-btn { margin-top: 0; width: auto; min-width: 132px; height: 44px; padding: 0 20px; flex-shrink: 0; }
.pay-foot-note { margin-top: 8px; font-size: 12px; color: var(--ink-3); text-align: center; }
.desk-msg { margin-top: 12px; font-size: 13px; }

.cust-card { position: relative; }
.cust-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px; }
.order-pick-btn { min-height: 32px; height: 32px; padding: 0 10px; font-size: 12px; border-radius: 8px; }
.order-listbox {
  position: absolute; top: 50px; left: 12px; right: 12px; z-index: 20;
  background: #fff; border: 1px solid var(--line); border-radius: 10px;
  box-shadow: 0 12px 30px rgba(0, 0, 0, 0.12); padding: 6px; margin: 0; list-style: none;
  max-height: 280px; overflow-y: auto;
}
.order-listbox li { margin: 0; }
.opt-btn { width: 100%; text-align: left; border: none; background: transparent; padding: 9px 10px; border-radius: 8px; cursor: pointer; font-size: 13px; color: var(--ink); display: flex; flex-direction: column; gap: 2px; }
.opt-btn:hover { background: var(--surface-soft); }
.opt-sub { font-size: 12px; color: var(--ink-3); }
.opt-empty { font-size: 12px; color: var(--ink-3); padding: 8px 10px; }
.cust-line1 { display: flex; align-items: center; justify-content: space-between; font-size: 15px; }
.cust-phone-row { display: flex; align-items: center; gap: 10px; margin-top: 6px; }
.cust-phone { font-size: 17px; font-weight: 700; letter-spacing: 0.03em; font-variant-numeric: tabular-nums; }
.mini-copy { border: 1px solid var(--line); background: var(--surface-soft); border-radius: 6px; padding: 3px 9px; font-size: 12px; color: var(--pine); cursor: pointer; }
.cust-code { margin-top: 6px; font-size: 13px; color: var(--ink-2); }
.cust-code b { color: var(--pine); font-size: 15px; letter-spacing: 0.08em; }
.cust-addr { margin-top: 5px; font-size: 13px; color: var(--ink-2); }
.cust-remark { margin-top: 8px; font-size: 12px; padding: 6px 9px; }
.cust-order-no { margin-top: 8px; font-size: 12px; color: var(--ink-3); line-height: 1.5; }
.walkin-hint { font-size: 13px; color: var(--ink-2); margin-bottom: 8px; }
.walkin-inputs { display: flex; gap: 8px; }
.cust-card { display: flex; flex-direction: column; }
.walkin-body { margin: auto 0; }
.cust-card .walkin-inputs { flex-direction: column; gap: 10px; }
.cust-card .walkin-inputs .u-plain-input { height: 40px; font-size: 14px; }
.u-plain-input {
  width: 100%; min-width: 0; box-sizing: border-box; height: 38px; padding: 0 10px;
  border: 1px solid var(--hairline); border-radius: 9px; font-size: 13px; color: var(--ink); outline: none; background: #fff;
}
.u-plain-input:focus { border-color: var(--pine); box-shadow: 0 0 0 3px rgba(47, 93, 58, 0.1); }
.copy-tip { font-size: 12px; color: var(--pine); }

.bill-empty { padding: 16px 0; font-size: 13px; color: var(--ink-3); border-bottom: 1px solid var(--line-soft); }
.locked-note { padding: 10px 0; font-size: 13px; line-height: 1.7; color: var(--danger); }
.bill-row { display: flex; align-items: center; gap: 6px; padding: 8px 0; border-bottom: 1px solid var(--line-soft); font-size: 14px; }
.bill-edit { flex: 1; min-width: 0; display: flex; align-items: center; gap: 6px; border: none; background: transparent; color: inherit; font-size: inherit; padding: 0; cursor: pointer; text-align: left; }
.bill-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bill-qty { color: var(--ink-3); font-size: 12px; white-space: nowrap; font-variant-numeric: tabular-nums; }
.bill-amt { font-weight: 700; white-space: nowrap; font-variant-numeric: tabular-nums; }
.bill-del { width: 36px; height: 36px; color: var(--ink-3); font-size: 16px; cursor: pointer; flex-shrink: 0; border: none; background: transparent; border-radius: 8px; }

.disc-box { margin-top: 12px; padding-top: 10px; border-top: 1px dashed var(--line); }
.disc-chips { display: flex; gap: 8px; flex-wrap: wrap; }
.u-chip.on { background: var(--pine); border-color: var(--pine); color: #fff; }
.disc-input-row { display: flex; align-items: center; gap: 8px; margin-top: 8px; font-size: 13px; color: var(--ink-2); }
.discount-input { max-width: 140px; }
.remark-input { margin-top: 8px; }
.remark-chips { display: flex; gap: 8px; margin-top: 10px; flex-wrap: wrap; }
.remark-chip { min-height: 28px; height: 28px; font-size: 12px; }
.chip-on { background: #e6f0e8 !important; border-color: var(--pine) !important; color: var(--pine) !important; font-weight: 600; }

.total-break { margin-top: 12px; font-size: 13px; color: var(--ink-2); }
.tb-row { display: flex; justify-content: space-between; padding: 2px 0; }
.tb-row.disc span:last-child { color: var(--ochre); font-weight: 600; }
.total-row { display: flex; align-items: baseline; justify-content: space-between; padding: 6px 0 4px; }
.total-label { font-size: 15px; font-weight: 700; }
.total-num { font-family: var(--font-serif, "Noto Serif SC", serif); font-size: 34px; font-weight: 700; color: var(--pine); font-variant-numeric: tabular-nums; }

.field-label { font-size: 12px; color: var(--ink-3); margin-top: 12px; }
.radio-row { display: flex; gap: 12px; margin-top: 8px; flex-wrap: wrap; }
.radio-item { display: inline-flex; align-items: center; gap: 8px; min-height: 40px; padding: 0 12px; border-radius: 10px; border: 1px solid var(--line); background: #fff; font-size: 14px; color: var(--ink); cursor: pointer; }
.radio-item:disabled { opacity: 0.55; cursor: not-allowed; }
.rdot { width: 16px; height: 16px; border-radius: 50%; border: 1.5px solid var(--ink-3); display: inline-flex; align-items: center; justify-content: center; box-sizing: border-box; }
.rdot.on { border-color: var(--pine); }
.rdot.on::after { content: ""; width: 8px; height: 8px; border-radius: 50%; background: var(--pine); }
.pay-btn { margin-top: 16px; width: 100%; min-height: 50px; font-size: 16px; }
.pay-progress { margin-top: 8px; height: 3px; background: var(--line-soft); overflow: hidden; border-radius: 3px; }
.pay-progress-bar { height: 100%; width: 40%; background: var(--pine); animation: pay-progress 650ms ease-out infinite; }
@keyframes pay-progress { from { transform: translateX(-100%); } to { transform: translateX(350%); } }

.summary { margin-top: 16px; padding-top: 12px; border-top: 1px solid var(--line-soft); font-size: 12px; color: var(--ink-3); display: flex; justify-content: space-between; flex-wrap: wrap; gap: 4px; }
.summary-num { color: var(--ink); font-weight: 600; }

.paid-box { padding: 8px 0; }
.paid-head { display: flex; align-items: center; justify-content: space-between; }
.paid-title { font-size: 16px; font-weight: 700; color: var(--pine); }
.paid-detail { font-size: 13px; color: var(--ink-2); margin-top: 10px; line-height: 1.9; }
.paid-amt { font-size: 20px; font-weight: 700; color: var(--pine); }
.again-btn { margin-top: 14px; width: 100%; }

/* 手机专用 */
.desk-mobile { padding: 12px 12px 0; }
.mob-head { padding: 6px 2px 12px; }
.mob-cat-panel { padding: 12px; margin-bottom: 10px; }
.mob-search { width: 100%; box-sizing: border-box; }
.mob-group-chips { display: flex; gap: 6px; overflow-x: auto; padding: 10px 0 6px; }
.mob-group-chips .u-chip { flex-shrink: 0; height: 32px; font-size: 12px; }
.mob-cat-scroll {
  display: flex; gap: 8px; overflow-x: auto; padding: 4px 0 8px;
  mask-image: linear-gradient(to right, #000 88%, transparent 100%);
  -webkit-mask-image: linear-gradient(to right, #000 88%, transparent 100%);
}
.mob-cat-chip { flex-shrink: 0; font-variant-numeric: tabular-nums; }
.mob-weigh { padding: 14px; margin-bottom: 10px; }
.mob-weigh .amount { font-size: 44px; }
.mob-line-amt { margin-left: auto; font-size: 15px; font-weight: 700; color: var(--pine); }
.mob-weigh .step-btn { min-height: 44px; height: 44px; min-width: 56px; }
.mob-weigh .add-btn { margin-top: 12px; width: 100%; }
.mob-cust { padding: 12px 14px; margin-bottom: 10px; }
.mob-bill-sheet { padding: 14px; margin-bottom: 10px; }
.mob-pay-bar {
  position: sticky; bottom: 0; z-index: 15; margin: 0 -12px;
  background: rgba(250, 250, 247, 0.98); border-top: 1px solid var(--line);
  padding: 10px 12px calc(10px + env(safe-area-inset-bottom));
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  box-shadow: 0 -4px 16px rgba(0, 0, 0, 0.06);
}
.mob-bill-toggle { border: none; background: transparent; text-align: left; font-size: 13px; color: var(--ink-2); padding: 8px 0; cursor: pointer; }
.mob-bill-toggle strong { color: var(--pine); font-size: 18px; }
.mob-pay-btn { min-width: 136px; min-height: 48px; }
.mob-spacer { height: 12px; }

@media (max-width: 1180px) and (min-width: 769px) {
  .desk-topbar { padding: 4px 14px; }
  .desk-workspace { grid-template-columns: 280px minmax(0, 1fr); gap: 12px; padding: 0 14px 16px; min-height: calc(100vh - 84px); }
  .desk-side-top { grid-template-columns: minmax(0, 1fr); }
  .bill-main-grid { grid-template-columns: minmax(0, 1fr) 300px; gap: 12px; }
  .big-input { font-size: 44px; }
}

.topbar-right { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.mode-seg { display: inline-flex; background: var(--surface-soft); border: 1px solid var(--line); border-radius: var(--r-pill); padding: 4px; gap: 4px; }
.mode-btn { border: none; background: transparent; padding: 8px 16px; min-height: 38px; border-radius: var(--r-pill); font-size: 14px; font-weight: 600; color: var(--ink-2); cursor: pointer; font-family: inherit; }
.mode-btn.on { background: #fff; color: var(--ink); box-shadow: 0 1px 4px rgba(26,26,24,0.08); border: 1px solid var(--hairline); }
.mode-btn:disabled { opacity: 0.55; cursor: not-allowed; }
.mob-mode-seg { margin-top: 10px; width: 100%; }
.mob-mode-seg .mode-btn { flex: 1; min-height: 40px; padding: 6px 8px; font-size: 13px; }
.mixed-cols { grid-template-columns: minmax(0, 1fr) 420px; max-width: 1440px; margin: 0 auto; padding: 0 24px; box-sizing: border-box; }
.mixed-main-card { padding: 20px 22px; }
.col-head-row { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
.mixed-sub { margin: 8px 0 18px; font-size: 13px; }
.mixed-inputs-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.mixed-field-card { background: var(--surface-soft); border: 1px solid var(--line-soft); border-radius: var(--r-md); padding: 16px; }
.mixed-big-input { width: 100%; box-sizing: border-box; font-size: 36px; font-weight: 700; font-family: var(--serif); border: 1px solid var(--hairline); border-radius: var(--r-sm); padding: 12px 14px; background: #fff; color: var(--ink); font-variant-numeric: tabular-nums; min-height: 64px; }
.mixed-big-input:focus { outline: none; border-color: var(--pine); box-shadow: 0 0 0 3px rgba(47, 93, 58, 0.12); }
.ref-price-bar { margin-top: 16px; background: var(--pine-tint); color: var(--pine-deep); border-radius: var(--r-sm); padding: 11px 14px; font-size: 13px; }
.mixed-guide-card {
  margin-top: 14px; background: var(--surface-soft); border: 1px solid var(--line-soft);
  border-radius: var(--r-md); padding: 14px 16px;
}
.mixed-guide-steps { display: flex; flex-wrap: wrap; gap: 8px 18px; font-size: 14px; font-weight: 600; color: var(--ink); }
.mixed-guide-steps b { color: var(--pine); margin-right: 4px; }
.mixed-guide-note { margin-top: 8px; font-size: 13px; color: var(--ink-2); line-height: 1.6; }
.mix-bill-hint { padding: 14px 0; font-size: 13px; color: var(--ink-3); }
.mob-cust-edit { padding: 12px 14px; margin-bottom: 10px; }
.mob-cust-edit .col-head-sm { display: block; margin-bottom: 8px; }
.credit-phone-hint { margin-top: 8px; font-size: 13px; font-weight: 600; color: var(--danger); }
.mix-bill-preview { padding: 10px 0 12px; border-bottom: 1px solid var(--hairline-soft); }
.mix-bill-preview .bill-row { display: flex; justify-content: space-between; font-size: 14px; font-weight: 600; }
.mixed-cust-inputs { margin-top: 12px; display: flex; flex-direction: column; gap: 8px; }
.paid-actions { display: flex; flex-direction: column; gap: 8px; margin-top: 12px; }
.paid-actions .again-btn { margin-top: 0; }
.print-btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; min-height: 42px; }
.receipt-preview { margin-top: 16px; background: var(--board); border-radius: var(--r-sm); padding: 14px 10px; display: flex; justify-content: center; }
.mixed-mob { margin: 12px; padding: 16px; display: flex; flex-direction: column; gap: 10px; }
.mixed-mob .step-row { margin-bottom: 6px; }
.mob-walkin-inputs { display: flex; flex-direction: column; gap: 8px; margin-top: 10px; }
.mob-walkin-inputs .u-plain-input { width: 100%; min-height: 42px; }
.mixed-mob .mixed-big-input { font-size: 30px; }
@media (max-width: 1024px) {
  .mixed-inputs-grid { grid-template-columns: 1fr; }
}
.void-entry { margin-top: 4px; }
.void-open-btn {
  border: none; background: transparent; color: var(--ink-2); font-size: 12px;
  text-decoration: underline; text-underline-offset: 3px; cursor: pointer; padding: 4px 0;
}
.void-open-btn:hover { color: var(--err, #a6341f); }
.void-done-tip { margin-bottom: 10px; font-size: 13px; }

@media print {
  .receipt-preview, .void-entry, .void-done-tip { display: none !important; }
}
</style>
