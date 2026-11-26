<script setup lang="ts">
const menus = [
  { path: "/orders", label: "订单看板" },
  { path: "/desk", label: "称重结算台" },
  { path: "/prices", label: "价目表" },
  { path: "/ledger", label: "流水账" },
  { path: "/settings", label: "设置" },
];
</script>

<template>
  <el-container style="min-height: 100vh">
    <el-aside width="200px">
      <el-menu router :default-active="$route.path">
        <el-menu-item v-for="m in menus" :key="m.path" :index="m.path">
          {{ m.label }}
        </el-menu-item>
      </el-menu>
    </el-aside>
    <el-main>
      <router-view />
    </el-main>
  </el-container>
</template>
