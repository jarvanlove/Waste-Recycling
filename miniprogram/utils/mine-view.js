// 我的页纯函数：结算记录映射 + 地址行格式（node 可断言，页面只做渲染）
const { summaryLine, settleMethodText } = require("./order-view.js");

// 下单 payload 与展示共用：text · contact（与流水账摘要的 · 切分协同，联系人电话有固定位置）
function addressLine(address) {
  return `${address.text} · ${address.contact}`;
}

function _dateText(iso) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${d.getMonth() + 1}月${d.getDate()}日`;
}

// 结算记录 = 已完成且有结算的订单（settled_at 倒序）；金额/方式原样映射，不伪造。
// status 必须为 done：结算瞬间 READ COMMITTED 可能拼出"旧状态+新结算字段"的混合快照。
function buildSettleRecords(orders) {
  return (orders || [])
    .filter((o) => o.status === "done" && o.settled_amount != null && o.settled_at)
    .sort((a, b) => new Date(b.settled_at) - new Date(a.settled_at))
    .map((o) => ({
      date: _dateText(o.settled_at),
      summary: summaryLine(o),
      amountText: o.settled_amount,
      methodText: settleMethodText(o.settle_method),
    }));
}

module.exports = { addressLine, buildSettleRecords };
