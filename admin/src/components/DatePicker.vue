<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import UiIcon from "./UiIcon.vue";

/* 自绘日期选择器：支持直接键入 YYYY-MM-DD（含 8 位数字掩码）+ 点击日历图标弹出月历点选。
   不使用原生 <input type="date">，保持全站禁原生控件铁律。 */
const props = withDefaults(
  defineProps<{
    modelValue: string;
    placeholder?: string;
    ariaLabel?: string;
    labelledby?: string;
    align?: "left" | "right";
  }>(),
  { placeholder: "选择日期", ariaLabel: "日期", labelledby: undefined, align: "left" },
);
const emit = defineEmits<{ "update:modelValue": [value: string]; change: [value: string] }>();

const WDAYS = ["一", "二", "三", "四", "五", "六", "日"];
const open = ref(false);
const rootRef = ref<HTMLElement | null>(null);
const inputRef = ref<HTMLInputElement | null>(null);

function isValidDay(v: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(v)) return false;
  const [y, m, d] = v.split("-").map(Number);
  const dt = new Date(y, m - 1, d);
  return dt.getFullYear() === y && dt.getMonth() === m - 1 && dt.getDate() === d;
}
function pad(n: number) {
  return String(n).padStart(2, "0");
}
function fmtDate(d: Date) {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}
function monthStartOf(v: string): Date {
  if (isValidDay(v)) {
    const [y, m] = v.split("-").map(Number);
    return new Date(y, m - 1, 1);
  }
  const n = new Date();
  return new Date(n.getFullYear(), n.getMonth(), 1);
}

const viewMonth = ref<Date>(monthStartOf(props.modelValue));
const todayIso = computed(() => fmtDate(new Date()));

watch(
  () => props.modelValue,
  (v) => {
    if (isValidDay(v)) viewMonth.value = monthStartOf(v);
  },
);

const viewTitle = computed(() => `${viewMonth.value.getFullYear()}年${viewMonth.value.getMonth() + 1}月`);

const cells = computed(() => {
  const y = viewMonth.value.getFullYear();
  const m = viewMonth.value.getMonth();
  const firstOffset = (new Date(y, m, 1).getDay() + 6) % 7; // 周一开头
  const start = new Date(y, m, 1 - firstOffset);
  const list: { value: string; day: number; inMonth: boolean }[] = [];
  for (let i = 0; i < 42; i++) {
    const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
    list.push({ value: fmtDate(d), day: d.getDate(), inMonth: d.getMonth() === m });
  }
  return list;
});

function openCalendar() {
  viewMonth.value = monthStartOf(props.modelValue);
  open.value = true;
}
function toggleCalendar() {
  if (open.value) open.value = false;
  else openCalendar();
}
function shiftMonth(delta: number) {
  const cur = viewMonth.value;
  viewMonth.value = new Date(cur.getFullYear(), cur.getMonth() + delta, 1);
}
function pick(val: string) {
  emit("update:modelValue", val);
  emit("change", val);
  open.value = false;
}
function onInput(e: Event) {
  const el = e.target as HTMLInputElement;
  const raw = el.value;
  if (/[^\d-]/.test(raw)) {
    emit("update:modelValue", raw);
    return;
  }
  const digits = raw.replace(/-/g, "").slice(0, 8);
  const next = digits.length <= 4
    ? digits
    : digits.length <= 6
      ? `${digits.slice(0, 4)}-${digits.slice(4)}`
      : `${digits.slice(0, 4)}-${digits.slice(4, 6)}-${digits.slice(6)}`;
  el.value = next;
  emit("update:modelValue", next);
}
function onKeydown(e: KeyboardEvent) {
  if (e.key === "Escape") {
    open.value = false;
    inputRef.value?.focus();
  } else if (e.key === "Enter") {
    if (open.value) {
      open.value = false;
    }
  }
}
function onDocDown(e: MouseEvent) {
  if (open.value && rootRef.value && !rootRef.value.contains(e.target as Node)) open.value = false;
}
onMounted(() => document.addEventListener("mousedown", onDocDown));
onBeforeUnmount(() => document.removeEventListener("mousedown", onDocDown));
</script>

<template>
  <div ref="rootRef" class="dp" :class="{ 'dp-right': align === 'right' }" @keydown="onKeydown">
    <div class="dp-field" :class="{ 'dp-open': open }">
      <input
        ref="inputRef"
        class="date-input dp-input"
        type="text"
        :value="modelValue"
        :placeholder="placeholder"
        :aria-label="ariaLabel"
        :aria-labelledby="labelledby"
        @input="onInput"
      />
      <button
        type="button"
        class="dp-cal-btn"
        :aria-label="`${ariaLabel}日历选择`"
        aria-haspopup="dialog"
        :aria-expanded="open"
        @click="toggleCalendar"
      >
        <UiIcon name="calendar" :size="15" />
      </button>
    </div>

    <div v-if="open" class="dp-pop" role="dialog" aria-label="选择日期">
      <div class="dp-head">
        <button type="button" class="dp-nav" aria-label="上个月" @click="shiftMonth(-1)">‹</button>
        <span class="dp-title">{{ viewTitle }}</span>
        <button type="button" class="dp-nav" aria-label="下个月" @click="shiftMonth(1)">›</button>
      </div>
      <div class="dp-wdays">
        <span v-for="w in WDAYS" :key="w">{{ w }}</span>
      </div>
      <div class="dp-grid">
        <button
          v-for="(c, i) in cells"
          :key="i"
          type="button"
          class="dp-day"
          :class="{ muted: !c.inMonth, sel: c.value === modelValue, today: c.value === todayIso }"
          :tabindex="c.inMonth ? 0 : -1"
          :aria-label="c.value"
          @click="pick(c.value)"
        >{{ c.day }}</button>
      </div>
      <div class="dp-foot">
        <button type="button" class="dp-foot-btn" @click="pick(todayIso)">今天</button>
        <button type="button" class="dp-foot-btn" @click="pick('')">清空</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.dp { position: relative; display: inline-block; }
.dp-field {
  display: inline-flex; align-items: center;
  width: 154px; height: 38px; box-sizing: border-box;
  background: #ffffff; border: 1px solid var(--line, #d5d4cc); border-radius: 9px;
  padding-left: 10px; transition: border-color 80ms ease-out;
}
.dp-field:hover { border-color: var(--pine, #2f5d3a); }
.dp-field.dp-open,
.dp-field:focus-within {
  border-color: var(--pine, #2f5d3a);
  box-shadow: 0 0 0 3px rgba(47, 93, 58, 0.1);
}
.dp-input {
  flex: 1; min-width: 0; width: 100%; border: none; outline: none;
  background: transparent; color: var(--ink, #1a1a18);
  font-size: 13px; font-family: inherit; font-variant-numeric: tabular-nums;
  padding: 0; height: 36px;
}
.dp-input:focus-visible { outline: none; }
.dp-cal-btn {
  width: 36px; height: 36px; flex-shrink: 0;
  display: inline-flex; align-items: center; justify-content: center;
  border: none; background: transparent; color: var(--pine, #2f5d3a); cursor: pointer; border-radius: 7px;
}
.dp-cal-btn:hover { background: var(--pine-tint, #e8f0ea); }
.dp-cal-btn:focus-visible { outline: 2px solid var(--pine, #2f5d3a); outline-offset: -2px; }

.dp-pop {
  position: absolute; top: calc(100% + 6px); left: 0; z-index: 80;
  width: 276px; box-sizing: border-box; background: #ffffff;
  border: 1px solid var(--line-soft, #e6e5dd); border-radius: 12px;
  box-shadow: 0 12px 32px rgba(26, 26, 24, 0.14); padding: 12px;
}
.dp-right .dp-pop { left: auto; right: 0; }
.dp-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
.dp-title { font-size: 14px; font-weight: 700; color: var(--ink, #1a1a18); font-variant-numeric: tabular-nums; }
.dp-nav {
  width: 32px; height: 32px; border-radius: 8px; border: 1px solid var(--line-soft, #e6e5dd);
  background: var(--surface-soft, #f6f6f2); color: var(--ink, #1a1a18); font-size: 18px; line-height: 1; cursor: pointer;
}
.dp-nav:hover { background: var(--pine-tint, #e8f0ea); color: var(--pine, #2f5d3a); }
.dp-wdays { display: grid; grid-template-columns: repeat(7, 1fr); text-align: center; font-size: 12px; color: var(--ink-3, #6b6962); margin-bottom: 4px; }
.dp-grid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 2px; }
.dp-day {
  height: 32px; border: 1px solid transparent; border-radius: 8px; background: transparent;
  font-size: 13px; font-family: inherit; color: var(--ink, #1a1a18); cursor: pointer; font-variant-numeric: tabular-nums;
}
.dp-day:hover { background: var(--pine-tint, #e8f0ea); }
.dp-day.muted { color: #a5a59c; }
.dp-day.today { border-color: var(--pine, #2f5d3a); }
.dp-day.sel { background: var(--pine, #2f5d3a); color: #ffffff; font-weight: 700; }
.dp-day:focus-visible { outline: 2px solid var(--pine, #2f5d3a); outline-offset: 1px; }
.dp-foot { display: flex; justify-content: space-between; margin-top: 8px; padding-top: 8px; border-top: 1px solid var(--line-soft, #e6e5dd); }
.dp-foot-btn {
  min-height: 30px; padding: 0 12px; border-radius: 8px; border: 1px solid var(--line-soft, #e6e5dd);
  background: #ffffff; color: var(--pine, #2f5d3a); font-size: 12px; font-weight: 600; cursor: pointer;
}
.dp-foot-btn:hover { background: var(--pine-tint, #e8f0ea); }
</style>
