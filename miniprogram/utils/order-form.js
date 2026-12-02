// 下单页纯函数：勾选状态、估重输入校验、明细构建、预估金额、涨跌速览。
// 不依赖 wx，node 可直测；页面负责 setData 与请求。

function togglePick(picked, name) {
  const next = Object.assign({}, picked);
  if (next[name] !== undefined) delete next[name];
  else next[name] = "";
  return next;
}

function setQty(picked, name, value) {
  if (value !== "" && !/^\d*\.?\d*$/.test(value)) return picked;
  const next = Object.assign({}, picked);
  next[name] = value;
  return next;
}

function parseQty(value) {
  const n = parseFloat(value);
  return Number.isFinite(n) && n > 0 ? n : null;
}

// picked(name->qty字符串) + priceMap(name->{category_id,price,unit,pricing_type}) → API items
function buildItems(picked, priceMap) {
  const items = [];
  for (const name of Object.keys(picked)) {
    const qty = parseQty(picked[name]);
    const meta = priceMap[name];
    if (qty === null || !meta) continue;
    if (meta.pricing_type === "unit") {
      items.push({ category_id: meta.category_id, quantity: Math.floor(qty) });
    } else {
      items.push({ category_id: meta.category_id, weight: String(qty) });
    }
  }
  return items;
}

function estimatedTotal(picked, priceMap) {
  let total = 0;
  for (const name of Object.keys(picked)) {
    const qty = parseQty(picked[name]);
    const meta = priceMap[name];
    if (qty === null || !meta) continue;
    total += qty * Number(meta.price);
  }
  return total.toFixed(2);
}

// 涨跌速览：涨幅最大与跌幅最大各一条（原型下单页顶部两行）
function topMovers(items) {
  let up = null;
  let down = null;
  for (const item of items || []) {
    const cur = Number(item.unit_price);
    const prev = item.prev_price === null || item.prev_price === undefined ? NaN : Number(item.prev_price);
    const d = Math.round((cur - prev) * 100) / 100;
    if (!Number.isFinite(d) || d === 0) continue;
    if (d > 0 && (up === null || d > up.d)) up = { item, d };
    if (d < 0 && (down === null || d < down.d)) down = { item, d };
  }
  const out = [];
  for (const entry of [up, down]) {
    if (entry === null) continue;
    out.push({
      category_name: entry.item.category_name,
      chgText: `${entry.d > 0 ? "▲" : "▼"} 较昨日 ${entry.d > 0 ? "+" : "-"}${Math.abs(entry.d).toFixed(2)}`,
      chgUp: entry.d > 0,
    });
  }
  return out;
}

module.exports = { togglePick, setQty, buildItems, estimatedTotal, topMovers };
