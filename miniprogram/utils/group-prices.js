// 今日价目按大类分组；parent_name 为 null 归入"其他"。
// 每条附加展示字段：priceText（整数不带小数，原型 fmtPrice）、chgText/chgUp（涨跌，平或无昨日价不显示）。
function fmtPrice(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return String(value);
  return n.toFixed(2);
}

function withDisplay(item) {
  const out = Object.assign({}, item, { priceText: fmtPrice(item.unit_price) });
  const cur = Number(item.unit_price);
  const prev = item.prev_price === null || item.prev_price === undefined ? NaN : Number(item.prev_price);
  const d = Math.round((cur - prev) * 100) / 100;
  if (!Number.isFinite(d) || d === 0) {
    out.chgText = "";
    out.chgShort = "";
    out.chgUp = false;
    out.chgFlat = Number.isFinite(d) && d === 0;
  } else {
    out.chgText = `${d > 0 ? "▲" : "▼"} 较昨日 ${d > 0 ? "+" : "-"}${Math.abs(d).toFixed(2)}`;
    out.chgShort = `${d > 0 ? "▲" : "▼"}${Math.abs(d).toFixed(2)}`;
    out.chgUp = d > 0;
    out.chgFlat = false;
  }
  if (out.chgFlat) out.chgShort = "平";
  return out;
}

function groupPrices(items) {
  const order = [];
  const byParent = {};
  for (const item of items || []) {
    const parent = item.parent_name || "其他";
    if (!byParent[parent]) {
      byParent[parent] = [];
      order.push(parent);
    }
    byParent[parent].push(withDisplay(item));
  }
  return order.map((parent_name) => ({ parent_name, items: byParent[parent_name] }));
}

module.exports = { groupPrices };
