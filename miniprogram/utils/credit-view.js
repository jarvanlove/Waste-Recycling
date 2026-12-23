// 我的欠款展示纯函数（0.25.0）：只读展示，线下结清，不支持线上支付。

function money2(v) {
  const n = Number(v);
  return Number.isFinite(n) ? n.toFixed(2) : "0.00";
}

function fmtTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso).slice(0, 16).replace("T", " ");
  const p = (n) => String(n).padStart(2, "0");
  return `${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

function buildCreditView(detail) {
  const d = detail || {};
  const balance = Number(d.balance) || 0;
  const rawRecords = Array.isArray(d.records) ? d.records : [];
  const records = rawRecords.slice().reverse().map((r) => {
    const isDebit = r.kind === "debit";
    return {
      id: r.id,
      kindLabel: isDebit ? "赊账挂账" : "还款销账",
      isDebit,
      memo: String(r.memo || "").replace(/\s*赊账挂账$/, "") || (isDebit ? "称重赊账" : "还款"),
      timeText: fmtTime(r.created_at),
      balanceText: `¥${money2(r.balance_after)}`,
      amountText: `${isDebit ? "+" : "-"}¥${money2(r.amount)}`,
    };
  });
  return {
    balance: money2(balance),
    balanceText: `¥${money2(balance)}`,
    hasDebt: balance > 0,
    records,
  };
}

module.exports = { buildCreditView };
