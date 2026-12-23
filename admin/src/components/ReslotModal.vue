<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { updateSlot } from "../api/orders";
import UiIcon from "./UiIcon.vue";
import {
  SLOT_OPTIONS,
  isSlotExpired,
  isValidIsoDate,
  localIsoDate,
  slotLabel,
} from "../utils/order-time";

interface ReslotOrder {
  id: number;
  order_no: string;
  type: string;
  contact_name?: string;
  time_slot: string | null;
  slot_date?: string | null;
}

const props = defineProps<{ order: ReslotOrder | null }>();
const emit = defineEmits<{ close: []; saved: [] }>();

const customDate = ref("");
// 单一日期数据源：selectedDate 仅由 customDate 派生，手动改「其他日期」时快捷卡高亮立即取消
const selectedDate = computed(() => customDate.value.trim());
const selectedSlot = ref("");
const activeIndex = ref(0);
const listboxRef = ref<HTMLElement | null>(null);
const saving = ref(false);
const errorMsg = ref("");

function todayIso(): string {
  return localIsoDate(new Date());
}

const quickDays = computed(() => {
  const base = new Date();
  base.setHours(0, 0, 0, 0);
  return [0, 1, 2].map((off) => {
    const d = new Date(base.getTime() + off * 86400000);
    return {
      iso: localIsoDate(d),
      label: off === 0 ? "今天" : off === 1 ? "明天" : "后天",
      sub: `${d.getMonth() + 1}月${d.getDate()}日`,
    };
  });
});

function firstAvailableSlot(dateIso: string): string {
  const now = new Date();
  const found = SLOT_OPTIONS.find((s) => !isSlotExpired(dateIso, s.label, now));
  return found ? found.label : "";
}

function pickSlotState(dateIso: string, preferred?: string | null) {
  const now = new Date();
  const prefOk = preferred && !isSlotExpired(dateIso, preferred, now) ? preferred : null;
  const slot = prefOk || firstAvailableSlot(dateIso);
  selectedSlot.value = slot;
  const idx = SLOT_OPTIONS.findIndex((s) => s.label === slot);
  activeIndex.value = idx >= 0 ? idx : 0;
}

function applyDate(dateIso: string, preferred?: string | null) {
  customDate.value = dateIso;
  pickSlotState(dateIso, preferred);
}

watch(
  () => props.order,
  (o) => {
    if (!o) return;
    errorMsg.value = "";
    saving.value = false;
    const today = todayIso();
    // 逾期单的旧日期已不可选：默认落到今天第一个未过时段，绝不默认选中已过期时间
    const initDate = o.slot_date && o.slot_date >= today ? o.slot_date : today;
    customDate.value = initDate;
    applyDate(initDate, o.time_slot || undefined);
  },
  { immediate: true },
);

function maskDateInput(v: string): string {
  const digits = v.replace(/[^\d]/g, "").slice(0, 8);
  if (digits.length <= 4) return digits;
  if (digits.length <= 6) return `${digits.slice(0, 4)}-${digits.slice(4)}`;
  return `${digits.slice(0, 4)}-${digits.slice(4, 6)}-${digits.slice(6)}`;
}

function onCustomDateInput(e: Event) {
  const el = e.target as HTMLInputElement | null;
  const masked = maskDateInput(customDate.value);
  if (customDate.value !== masked) customDate.value = masked;
  if (el && el.value !== masked) el.value = masked;
  if (isValidIsoDate(masked)) {
    pickSlotState(masked);
  }
}

const dateError = computed(() => {
  const v = customDate.value.trim();
  if (!v) return "请选择预约日期";
  if (!isValidIsoDate(v)) return "日期格式应为 YYYY-MM-DD";
  if (v < todayIso()) return "不能选择过去的日期";
  return "";
});

function chooseQuickDate(iso: string) {
  customDate.value = iso;
  applyDate(iso);
}

function chooseSlot(label: string) {
  if (isSlotExpired(selectedDate.value, label)) return;
  selectedSlot.value = label;
  activeIndex.value = SLOT_OPTIONS.findIndex((s) => s.label === label);
}

function moveFocus(step: number) {
  const now = new Date();
  const n = SLOT_OPTIONS.length;
  let next = activeIndex.value;
  for (let i = 0; i < n; i++) {
    next = (next + step + n) % n;
    if (!isSlotExpired(selectedDate.value, SLOT_OPTIONS[next].label, now)) {
      activeIndex.value = next;
      selectedSlot.value = SLOT_OPTIONS[next].label;
      return;
    }
  }
}

function onListboxKeydown(e: KeyboardEvent) {
  if (e.key === "ArrowDown") {
    e.preventDefault();
    moveFocus(1);
  } else if (e.key === "ArrowUp") {
    e.preventDefault();
    moveFocus(-1);
  } else if (e.key === "Home") {
    e.preventDefault();
    activeIndex.value = 0;
    moveFocus(0);
  } else if (e.key === "End") {
    e.preventDefault();
    activeIndex.value = SLOT_OPTIONS.length - 1;
    moveFocus(0);
  } else if (e.key === "Enter") {
    e.preventDefault();
    const label = SLOT_OPTIONS[activeIndex.value]?.label;
    if (label) chooseSlot(label);
  }
}

function onWindowKeydown(e: KeyboardEvent) {
  if (!props.order) return;
  if (e.key === "Escape") emit("close");
}
onMounted(() => window.addEventListener("keydown", onWindowKeydown));
onUnmounted(() => window.removeEventListener("keydown", onWindowKeydown));

async function confirm() {
  if (props.order === null || saving.value) return;
  if (dateError.value) {
    errorMsg.value = dateError.value;
    return;
  }
  if (!selectedSlot.value) {
    errorMsg.value = "该日期已无可约时段，请选择明天或其他日期";
    return;
  }
  saving.value = true;
  errorMsg.value = "";
  try {
    await updateSlot(props.order.id, selectedSlot.value, selectedDate.value);
    emit("saved");
    emit("close");
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
    errorMsg.value = typeof detail === "string" ? detail : "修改失败，请检查网络后重试";
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <div v-if="order" class="u-overlay reslot-overlay" @click.self="emit('close')">
    <div class="u-modal reslot-modal" role="dialog" aria-modal="true" aria-labelledby="reslot-title">
      <div class="reslot-head">
        <div>
          <div class="reslot-title" id="reslot-title">修改预约时间</div>
          <div class="reslot-sub">单号 {{ order.order_no }}{{ order.contact_name ? `（${order.contact_name}）` : "" }}</div>
        </div>
        <button type="button" class="reslot-close" aria-label="关闭改期弹窗" @click="emit('close')">
          <UiIcon name="x" :size="18" />
        </button>
      </div>
      <div class="reslot-current">当前预约：{{ slotLabel(order) }}</div>

      <div class="sec-label">选择日期</div>
      <div class="quick-dates">
        <button
          v-for="d in quickDays"
          :key="d.iso"
          type="button"
          class="q-day"
          :class="{ on: selectedDate === d.iso }"
          :aria-pressed="selectedDate === d.iso"
          @click="chooseQuickDate(d.iso)"
        >
          <span class="q-day-label">{{ d.label }}</span>
          <span class="q-day-sub">{{ d.sub }}</span>
        </button>
      </div>
      <div class="u-input custom-date" :class="{ 'input-err': dateError && customDate }">
        <UiIcon name="calendar" :size="16" />
        <span class="cd-prefix">其他日期：</span>
        <input
          v-model="customDate"
          type="text"
          inputmode="numeric"
          placeholder="YYYY-MM-DD"
          aria-label="其他预约日期（YYYY-MM-DD）"
          @input="onCustomDateInput"
        />
      </div>

      <div class="sec-label slot-sec">
        <span>{{ order.type === "dropoff" ? "选择预约时段" : "选择上门时段" }}</span>
        <span class="sec-hint">键盘 ↑ ↓ 选择　Enter 确认</span>
      </div>
      <div
        ref="listboxRef"
        class="slot-listbox"
        role="listbox"
        aria-label="预约时段"
        tabindex="0"
        :aria-activedescendant="`slot-opt-${activeIndex}`"
        @keydown="onListboxKeydown"
      >
        <div
          v-for="(s, idx) in SLOT_OPTIONS"
          :id="`slot-opt-${idx}`"
          :key="s.label"
          role="option"
          class="slot-opt"
          :class="{
            on: selectedSlot === s.label,
            disabled: isSlotExpired(selectedDate, s.label),
            active: activeIndex === idx && !isSlotExpired(selectedDate, s.label),
          }"
          :aria-selected="selectedSlot === s.label"
          :aria-disabled="isSlotExpired(selectedDate, s.label)"
          @click="chooseSlot(s.label)"
        >
          <span>{{ s.label }}（{{ s.tag }}）</span>
          <span v-if="isSlotExpired(selectedDate, s.label)" class="slot-opt-note">该时段已过，不可选</span>
          <span v-else-if="selectedSlot === s.label" class="slot-opt-sel">
            <UiIcon name="check" :size="16" :sw="2.2" /> 已选中
          </span>
          <span v-else class="slot-opt-note ok">可约</span>
        </div>
      </div>

      <div v-if="errorMsg" class="u-banner-err reslot-err" role="alert">{{ errorMsg }}</div>

      <div class="reslot-foot">
        <span class="reslot-note">确认后立即同步看板与订单详情</span>
        <div class="reslot-actions">
          <button type="button" class="d-btn d-btn-o" :disabled="saving" @click="emit('close')">取消</button>
          <button type="button" class="d-btn d-btn-p" :disabled="saving" @click="confirm">
            {{ saving ? "提交中…" : "确认修改时间" }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.reslot-modal { max-width: 540px; }
.reslot-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
.reslot-title { font-size: 19px; font-weight: 700; }
.reslot-sub { font-size: 13px; color: var(--ink-3); margin-top: 4px; word-break: break-all; }
.reslot-close {
  width: 44px;
  height: 44px;
  flex-shrink: 0;
  border-radius: 10px;
  border: none;
  background: var(--surface-soft);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--ink-2);
}
.reslot-current { margin-top: 8px; font-size: 12px; color: var(--ink-2); }
.sec-label { font-size: 13px; font-weight: 600; margin: 20px 0 8px; }
.slot-sec { display: flex; justify-content: space-between; align-items: baseline; }
.sec-hint { font-weight: 400; font-size: 12px; color: var(--ink-3); }
.quick-dates { display: flex; gap: 10px; }
.q-day {
  flex: 1;
  min-height: 58px;
  border-radius: 11px;
  border: 1.5px solid var(--line);
  background: #fff;
  padding: 8px 6px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: var(--ink-2);
}
.q-day.on { border-color: var(--pine); background: var(--pine-tint); color: var(--pine); }
.q-day-label { font-size: 14px; font-weight: 600; }
.q-day-sub { font-size: 12px; margin-top: 2px; }
.custom-date { margin-top: 10px; height: 44px; border-radius: 10px; }
.cd-prefix { font-size: 13px; white-space: nowrap; }
.input-err { border-color: var(--danger); }

.slot-listbox { border: 1px solid var(--line); border-radius: 12px; overflow: hidden; background: #fff; }
.slot-opt {
  min-height: 46px;
  padding: 11px 14px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  cursor: pointer;
  border-top: 1px solid var(--line-soft);
}
.slot-opt:first-child { border-top: none; }
.slot-opt.on {
  background: var(--pine-tint);
  color: var(--pine-deep);
  font-weight: 600;
}
.slot-opt.active:not(.disabled) { box-shadow: inset 0 0 0 2px rgba(47, 93, 58, 0.3); }
.slot-opt.disabled { background: var(--surface-soft); color: var(--ink-3); cursor: not-allowed; }
.slot-opt-note { font-size: 12px; }
.slot-opt-note.ok { color: var(--ink-3); }
.slot-opt-sel { display: inline-flex; align-items: center; gap: 5px; font-size: 13px; }
.reslot-err { margin-top: 14px; }
.reslot-foot { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-top: 20px; flex-wrap: wrap; }
.reslot-note { font-size: 12px; color: var(--ink-3); }
.reslot-actions { display: flex; gap: 10px; }

@media (max-width: 560px) {
  .reslot-modal { padding: 18px 16px; }
  .sec-hint { display: none; }
  .slot-opt { font-size: 13px; padding: 10px 11px; }
  .reslot-actions { width: 100%; }
  .reslot-actions .d-btn { flex: 1; }
}
</style>
