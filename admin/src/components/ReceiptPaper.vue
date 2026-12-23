<script setup lang="ts">
defineProps<{
  shopName: string;
  orderNo: string;
  dateText: string;
  verifyCode?: string;
  addr?: string;
  phone?: string;
  lines: { label: string; amount: string }[];
  grossText: string;
  discountText: string;
  amountText: string;
  methodText: string;
  isCredit?: boolean;
}>();
</script>

<template>
  <div class="receipt-paper">
    <div class="rp-shop">{{ shopName || "仓笑" }}</div>
    <div class="rp-sub">废品回收结算小票</div>
    <div v-if="addr || phone" class="rp-contact">{{ [addr, phone].filter(Boolean).join("　") }}</div>
    <div class="rp-dash"></div>
    <div class="rp-line"><span>单号</span><span class="rp-num">{{ orderNo }}</span></div>
    <div class="rp-line"><span>日期</span><span>{{ dateText }}</span></div>
    <div v-if="verifyCode" class="rp-line"><span>核对码</span><span class="rp-num">{{ verifyCode }}</span></div>
    <div class="rp-dash"></div>
    <div class="rp-line rp-head"><span>品名 / 重量 × 单价</span><span>金额</span></div>
    <div v-for="(l, i) in lines" :key="i" class="rp-line"><span>{{ l.label }}</span><span class="rp-amt">{{ l.amount }}</span></div>
    <div class="rp-dash"></div>
    <div class="rp-line"><span>原价合计</span><span class="rp-amt">¥{{ grossText }}</span></div>
    <div v-if="Number(discountText) > 0" class="rp-line"><span>抹零优惠</span><span class="rp-amt">-¥{{ discountText }}</span></div>
    <div class="rp-total"><span>{{ isCredit ? "赊账应付" : "实付金额" }}</span><span class="rp-big">¥{{ amountText }}</span></div>
    <div class="rp-method">结算方式：{{ methodText }}</div>
    <div v-if="isCredit" class="rp-credit">本次赊账未付 ¥{{ amountText }}，已记入客户欠款，请线下核对结清</div>
    <div class="rp-dash"></div>
    <div class="rp-thanks">谢谢惠顾　报价以称重日价目为准</div>
  </div>
</template>

<style scoped>
.receipt-paper {
  width: 304px;
  max-width: 100%;
  box-sizing: border-box;
  background: #fff;
  color: #111;
  font-family: "Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif;
  font-size: 13px;
  line-height: 1.65;
  padding: 20px 18px 24px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.08);
  border-radius: 4px;
}
.rp-shop { text-align: center; font-size: 22px; font-weight: 700; letter-spacing: 4px; }
.rp-sub { text-align: center; font-size: 12px; color: #444; margin-top: 2px; }
.rp-contact { text-align: center; font-size: 12px; color: #333; margin-top: 3px; word-break: break-all; }
.rp-dash { border-top: 1px dashed #333; margin: 11px 0; }
.rp-line { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; font-size: 12px; }
.rp-line > span:last-child { text-align: right; font-variant-numeric: tabular-nums; }
.rp-head { color: #333; margin-bottom: 5px; }
.rp-num, .rp-amt { font-variant-numeric: tabular-nums; font-weight: 600; }
.rp-total { display: flex; justify-content: space-between; align-items: baseline; font-size: 18px; font-weight: 700; margin-top: 5px; }
.rp-big { font-size: 24px; font-variant-numeric: tabular-nums; }
.rp-method { font-size: 12px; margin-top: 3px; }
.rp-credit { font-size: 12px; font-weight: 600; margin-top: 4px; color: #222; }
.rp-thanks { text-align: center; font-size: 12px; color: #444; }
</style>
