<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import { ElMessage } from "element-plus";

import {
  fetchCategories,
  fetchChanges,
  saveTodayPrices,
  type CategoryPriceRow,
  type PriceChange,
} from "../api/prices";

const rows = ref<CategoryPriceRow[]>([]);
const edits = reactive<Record<number, number | undefined>>({});
const loading = ref(false);
const saving = ref(false);
const loadError = ref(false);
const drawerVisible = ref(false);
const drawerTitle = ref("");
const changes = ref<PriceChange[]>([]);
let drawerSeq = 0;

async function load() {
  loading.value = true;
  loadError.value = false;
  try {
    rows.value = await fetchCategories();
  } catch {
    loadError.value = true;
    rows.value = [];
  } finally {
    loading.value = false;
  }
}

function changedItems() {
  return rows.value
    .filter((row) => {
      const edit = edits[row.category_id];
      return edit !== undefined && edit !== null && String(edit.toFixed(2)) !== row.unit_price;
    })
    .map((row) => ({ category_id: row.category_id, unit_price: edits[row.category_id]!.toFixed(2) }));
}

async function onSave() {
  const items = changedItems();
  if (items.length === 0) {
    ElMessage.info("没有改动");
    return;
  }
  saving.value = true;
  try {
    await saveTodayPrices(items);
    // 只清理本次已提交的草稿；保存期间新输入的行保留
    for (const item of items) delete edits[item.category_id];
    ElMessage.success("调价已保存，即时生效");
    await load();
  } catch {
    ElMessage.error("保存失败，请稍后重试");
  } finally {
    saving.value = false;
  }
}

async function openChanges(row: CategoryPriceRow) {
  const seq = ++drawerSeq;
  drawerTitle.value = `${row.name} · 调价记录`;
  changes.value = [];
  drawerVisible.value = true;
  try {
    const data = await fetchChanges(row.category_id);
    if (seq === drawerSeq) changes.value = data;
  } catch {
    if (seq === drawerSeq) ElMessage.error("调价记录加载失败");
  }
}

defineExpose({ edits, changes, drawerTitle, saving });

onMounted(load);
</script>

<template>
  <div class="prices-page">
    <div class="page-head">
      <h2 class="page-title">价目表</h2>
      <el-button type="primary" :loading="saving" :disabled="saving" @click="onSave">保存调价</el-button>
    </div>

    <el-alert
      v-if="loadError"
      title="价目加载失败，请确认后端已启动"
      type="error"
      :closable="false"
    />
    <el-empty v-else-if="!loading && rows.length === 0" description="暂无品类，请先运行种子脚本" />

    <el-table v-else :data="rows" v-loading="loading" row-key="category_id">
      <el-table-column prop="parent_name" label="大类" width="120" />
      <el-table-column prop="name" label="品类" width="140" />
      <el-table-column label="计价方式" width="100">
        <template #default="{ row }">{{ row.pricing_type === "unit" ? "按件" : "按重" }}</template>
      </el-table-column>
      <el-table-column label="当前价" width="140">
        <template #default="{ row }">
          <span v-if="row.unit_price" class="price">{{ row.unit_price }} 元/{{ row.unit }}</span>
          <span v-else class="unpriced">未定价</span>
        </template>
      </el-table-column>
      <el-table-column label="新价" width="180">
        <template #default="{ row }">
          <el-input-number
            v-model="edits[row.category_id]"
            :min="0"
            :precision="2"
            :placeholder="row.unit_price ?? '定价'"
            :disabled="saving"
            size="small"
          />
        </template>
      </el-table-column>
      <el-table-column label="操作">
        <template #default="{ row }">
          <el-button link type="primary" @click="openChanges(row)">记录</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-drawer v-model="drawerVisible" :title="drawerTitle" size="360px">
      <el-empty v-if="changes.length === 0" description="暂无调价记录" />
      <el-timeline v-else>
        <el-timeline-item v-for="(c, i) in changes" :key="i" :timestamp="c.changed_at">
          {{ c.old_price }} → {{ c.new_price }}
        </el-timeline-item>
      </el-timeline>
    </el-drawer>
  </div>
</template>

<style scoped>
.prices-page {
  background: var(--paper);
}

.page-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
}

.page-title {
  font-weight: 300;
  color: var(--ink);
  margin: 0;
}

.price {
  font-family: "Noto Serif SC", serif;
  color: var(--pine);
}

.unpriced {
  color: #8a8a85;
}
</style>
