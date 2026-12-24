<template>
  <div class="dup-bar" role="group" aria-label="同品类重复加入">
    <div class="dup-info">
      {{ name }}已有 <b>{{ oldQty }}{{ unit }}</b>，本次 <b>{{ newQty }}{{ unit }}</b>
    </div>
    <div class="dup-actions">
      <button type="button" class="dup-sum-btn d-btn d-btn-p" @click="$emit('accumulate')">
        累加为 {{ merged }}{{ unit }}
      </button>
      <button type="button" class="dup-overwrite-btn d-btn d-btn-o" @click="$emit('overwrite')">覆盖改重</button>
      <button type="button" class="dup-cancel" aria-label="取消重复品类选择" title="取消" @click="$emit('cancel')">×</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{ name: string; unit: string; oldQty: number; newQty: number }>();
defineEmits<{ accumulate: []; overwrite: []; cancel: [] }>();

const merged = computed(() => (Math.round((props.oldQty + props.newQty) * 100) / 100).toString());
</script>

<style scoped>
.dup-bar {
  margin-top: 10px; padding: 10px 12px; border-radius: var(--r-md, 10px);
  background: var(--pine-tint); border: 1px solid var(--pine-tint-2);
}
.dup-info { font-size: 12px; color: var(--ink); line-height: 1.5; margin-bottom: 8px; }
.dup-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.dup-sum-btn, .dup-overwrite-btn { font-size: 13px; min-height: 38px; padding: 0 12px; }
.dup-cancel {
  margin-left: auto; width: 32px; height: 32px; border-radius: 8px; border: 1px solid var(--line, #d8d4cb);
  background: var(--surface); color: var(--ink-2); font-size: 16px; cursor: pointer;
}
.dup-cancel:focus-visible, .dup-sum-btn:focus-visible, .dup-overwrite-btn:focus-visible {
  outline: 2px solid var(--pine); outline-offset: 2px;
}
</style>
