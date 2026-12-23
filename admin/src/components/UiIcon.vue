<script setup lang="ts">
import { computed } from "vue";
import { ICONS } from "../utils/icons";

const props = withDefaults(defineProps<{ name: string; size?: number; sw?: number }>(), {
  size: 18,
  sw: 1.8,
});
const markup = computed(() => ICONS[props.name] ?? "");
</script>

<template>
  <svg
    class="ui-icon"
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    :stroke-width="sw"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
    v-html="markup"
  />
</template>

<style scoped>
.ui-icon {
  display: inline-block;
  flex-shrink: 0;
  vertical-align: middle;
}
</style>
