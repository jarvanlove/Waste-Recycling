<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import {
  acceptOrder,
  cancelOrder,
  fetchBoard,
  updateSlot,
  type Board,
  type BoardOrder,
} from "../api/orders";

const router = useRouter();
const board = ref<Board | null>(null);
const touched = ref(false); // 交互后跨列移动才播 250ms 淡入（原型行为，首屏不闪）
const busy = ref(false);
const errorMsg = ref("");
const cancellingOrder = ref<BoardOrder | null>(null);

const now = new Date();
const dateNote = `${now.getMonth() + 1}月${now.getDate()}日`;

// 改时间循环（原型 SLOT_CYCLE 带时刻版）
const SLOT_CYCLE = [
  "今天上午 9:00–12:00",
  "今天下午 14:00–17:00",
  "今天晚上 18:00–20:00",
  "明天上午 9:00–12:00",
  "明天下午 14:00–17:00",
  "明天晚上 18:00–20:00",
];

const cols = computed(() => [
  { title: "待接单", list: board.value?.pending ?? [] },
  { title: "已接单", list: board.value?.accepted ?? [] },
  { title: "已完成", list: board.value?.done_today ?? [] },
]);

async function reload() {
  board.value = await fetchBoard();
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
    touched.value = true;
    await reload();
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
    errorMsg.value = typeof detail === "string" ? detail : "操作失败，请刷新重试";
  } finally {
    busy.value = false;
  }
}

const onAccept = (o: BoardOrder) => run(() => acceptOrder(o.id));
const onReslot = (o: BoardOrder) => {
  const idx = SLOT_CYCLE.indexOf(o.time_slot ?? "");
  const next = SLOT_CYCLE[(idx + 1) % SLOT_CYCLE.length];
  return run(() => updateSlot(o.id, next));
};
const askCancel = (o: BoardOrder) => {
  cancellingOrder.value = o;
};
const doCancel = () => {
  const target = cancellingOrder.value;
  cancellingOrder.value = null;
  if (target) void run(() => cancelOrder(target.id));
};
// 完成 = 去称重结算台（钱必入账），预载该单
const onDone = (o: BoardOrder) => router.push({ path: "/desk", query: { order: String(o.id) } });

const fmt = (v: string) => Number(v).toFixed(2);
</script>

<template>
  <div class="board-page">
    <div class="module-head">
      <span class="module-title">订单看板</span>
      <span class="module-note">{{ dateNote }}</span>
    </div>

    <div v-if="board" class="overview">
      <span>待接单 <span class="overview-num">{{ board.pending.length }}</span></span>
      <span>·</span>
      <span>今日已完成 <span class="overview-num">{{ board.done_today.length }}</span></span>
      <span>·</span>
      <span>已付 <span class="overview-paid">¥ {{ fmt(board.today_settled_total) }}</span></span>
    </div>

    <div v-if="errorMsg" class="error-line">{{ errorMsg }}</div>

    <div class="cols" :class="{ touched }">
      <div v-for="c in cols" :key="c.title" class="col">
        <div class="col-head">
          <span class="col-title">{{ c.title }}</span>
          <span class="col-count">{{ c.list.length }} 单</span>
        </div>
        <div v-if="c.list.length === 0" class="col-empty">○ 暂时没有单</div>
        <div v-for="o in c.list" :key="o.id" class="card">
          <div class="card-summary">{{ o.summary }}</div>
          <div class="card-meta">
            <span class="card-slot">{{ o.status === "done" ? "今日已完成" : "预约 " + (o.time_slot ?? "") }}</span>
            <span class="card-amt" :class="{ 'card-amt-done': o.status === 'done' }">
              {{ o.status === "done" ? "实付 " : "预估 " }}¥ {{ fmt(o.settled_amount ?? o.total_estimated) }}
            </span>
          </div>
          <div v-if="o.address" class="card-addr">{{ o.address }}</div>
          <div v-if="o.status === 'pending'" class="card-btns">
            <button class="card-btn btn-accept" :disabled="busy" @click="onAccept(o)">接单</button>
            <button class="card-btn btn-line" :disabled="busy" @click="askCancel(o)">取消</button>
          </div>
          <div v-else-if="o.status === 'accepted'" class="card-btns">
            <button class="card-btn btn-accept" :disabled="busy" @click="onDone(o)">完成</button>
            <button class="card-btn btn-line" :disabled="busy" @click="onReslot(o)">改时间</button>
            <button class="card-btn btn-line" :disabled="busy" @click="askCancel(o)">取消</button>
          </div>
          <div v-else class="card-done-tag">已入账 · 详见流水账</div>
        </div>
      </div>
    </div>

    <!-- 取消二次确认（复用价目页 overlay 模式） -->
    <div v-if="cancellingOrder" class="overlay" @click.self="cancellingOrder = null">
      <div class="modal">
        <div class="modal-title">确认取消该订单？</div>
        <div class="modal-body">{{ cancellingOrder.summary }} · {{ cancellingOrder.order_no }}</div>
        <div class="modal-btns">
          <button class="card-btn btn-accept" :disabled="busy" @click="doCancel">确认取消</button>
          <button class="card-btn btn-line" @click="cancellingOrder = null">再想想</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 与原型 dir-1-admin ordersStyles 一致 */
.board-page {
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

.module-note {
  font-size: 14px;
  color: #55534c;
  letter-spacing: 0.05em;
}

.overview {
  display: flex;
  align-items: baseline;
  gap: 10px;
  margin-top: 20px;
  font-size: 14px;
  color: #55534c;
}

.overview-num {
  font-family: "Noto Serif SC", serif;
  font-weight: 600;
  color: #1a1a18;
  font-size: 16px;
  font-variant-numeric: tabular-nums;
}

.overview-paid {
  font-family: "Noto Serif SC", serif;
  font-weight: 600;
  color: #2f5d3a;
  font-size: 16px;
  font-variant-numeric: tabular-nums;
}

.error-line {
  margin-top: 14px;
  font-size: 14px;
  color: #8a3b2e;
}

.cols {
  display: flex;
  gap: 24px;
  margin-top: 22px;
  align-items: flex-start;
}

.col {
  flex: 1;
  min-width: 0;
}

.col-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding-bottom: 10px;
  border-bottom: 1px solid #1a1a18;
}

.col-title {
  font-size: 14px;
  letter-spacing: 0.15em;
}

.col-count {
  font-family: "Noto Serif SC", serif;
  font-size: 14px;
  color: #55534c;
  font-variant-numeric: tabular-nums;
}

.col-empty {
  padding: 22px 0;
  font-size: 14px;
  color: #55534c;
  border-bottom: 1px solid rgba(26, 26, 24, 0.1);
  margin-top: 14px;
}

.card {
  border: 1px solid rgba(26, 26, 24, 0.16);
  padding: 14px 16px 12px;
  margin-top: 14px;
  background: #fafaf7;
}

/* 跨列移动：交互后挂载时 250ms 淡入上移 */
.touched .card {
  animation: card-in 250ms ease-out;
}

@keyframes card-in {
  from {
    opacity: 0;
    transform: translateY(10px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}

.card-summary {
  font-size: 15px;
  line-height: 1.5;
}

.card-meta {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-top: 8px;
}

.card-slot {
  font-size: 12px;
  color: #55534c;
  letter-spacing: 0.1em;
}

.card-amt {
  font-family: "Noto Serif SC", serif;
  font-size: 18px;
  font-weight: 600;
  color: #2f5d3a;
  font-variant-numeric: tabular-nums;
}

.card-amt-done {
  color: #1a1a18;
}

.card-addr {
  font-size: 12px;
  color: #55534c;
  margin-top: 4px;
}

.card-btns {
  display: flex;
  gap: 10px;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid rgba(26, 26, 24, 0.1);
}

.card-btn {
  flex: 1;
  height: 44px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 14px;
  letter-spacing: 0.15em;
  background: transparent;
  border-radius: 3px;
  cursor: pointer;
  font-family: inherit;
}

.btn-accept {
  border: 1px solid #2f5d3a;
  background: #2f5d3a;
  color: #fafaf7;
}

.btn-accept:disabled {
  opacity: 0.5;
  cursor: default;
}

.btn-line {
  border: 1px solid #1a1a18;
  color: #1a1a18;
}

.btn-line:disabled {
  opacity: 0.5;
  cursor: default;
}

.card-done-tag {
  font-size: 12px;
  color: #55534c;
  letter-spacing: 0.15em;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid rgba(26, 26, 24, 0.1);
}

/* 确认弹窗：与价目页一致的 overlay 模式 */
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
  width: 400px;
  background: #fafaf7;
  border: 1px solid #1a1a18;
  padding: 26px 28px 24px;
}

.modal-title {
  font-size: 16px;
  letter-spacing: 0.1em;
}

.modal-body {
  margin-top: 12px;
  font-size: 14px;
  color: #55534c;
}

.modal-btns {
  display: flex;
  gap: 10px;
  margin-top: 22px;
}
</style>
