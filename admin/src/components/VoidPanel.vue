<template>
  <div class="void-panel">
    <div class="void-chips">
      <button
        v-for="q in QUICK_REASONS"
        :key="q"
        type="button"
        class="u-chip void-chip"
        :class="{ 'chip-on': reason === q }"
        @click="reason = q; localErr = ''"
      >{{ q }}</button>
    </div>
    <input
      v-model="reason"
      class="void-input u-plain-input"
      type="text"
      maxlength="120"
      placeholder="红冲原因（至少 2 字）"
      aria-label="红冲原因"
      :disabled="busy"
      @input="localErr = ''"
    />
    <div v-if="localErr || error" class="void-err" role="alert">{{ localErr || error }}</div>
    <div class="void-btns">
      <button type="button" class="void-confirm-btn d-btn d-btn-p" :disabled="busy" @click="onConfirm">
        {{ busy ? "红冲中…" : "确认红冲" }}
      </button>
      <button type="button" class="d-btn d-btn-o" :disabled="busy" @click="$emit('cancel')">取消</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from "vue";

withDefaults(defineProps<{ busy?: boolean; error?: string }>(), { busy: false, error: "" });
const emit = defineEmits<{ submit: [reason: string]; cancel: [] }>();

const QUICK_REASONS = ["称错重", "单价输错", "付错方式"];
const reason = ref("");
const localErr = ref("");

function onConfirm() {
  const r = reason.value.trim();
  if (r.length < 2) {
    localErr.value = "请填写红冲原因（至少 2 字）";
    return;
  }
  localErr.value = "";
  emit("submit", r);
}
</script>

<style scoped>
.void-panel {
  margin-top: 10px; padding: 10px 12px; border-radius: var(--r-md, 10px);
  background: var(--surface-soft); border: 1px solid var(--line);
}
.void-chips { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 8px; }
.void-input {
  width: 100%; box-sizing: border-box; font-size: 13px; min-height: 38px;
  padding: 0 10px; border: 1px solid var(--line); border-radius: var(--r-sm);
  background: var(--surface); color: var(--ink); font-family: inherit;
}
.void-input:focus { outline: 2px solid var(--pine); outline-offset: 0; border-color: transparent; }
.void-err { font-size: 12px; color: var(--danger); margin-top: 6px; }
.void-btns { display: flex; gap: 8px; margin-top: 8px; }
.void-btns .d-btn { font-size: 13px; min-height: 38px; }
</style>
