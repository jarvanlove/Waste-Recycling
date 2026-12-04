// 下单页纯函数：勾选状态、估重输入校验、明细构建、预估金额、涨跌速览。
// 不依赖 wx，node 可直测；页面负责 setData 与请求。
const { addressLine } = require("./mine-view.js");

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

// 与服务端一致：单价(分)×数量(百分位)整数运算，行级 half-up 到分，再求和
function lineCents(price, qty) {
  const priceCents = Math.round(Number(price) * 100);
  const qtyH = Math.round(qty * 100);
  const product = priceCents * qtyH; // 单位 1e-4 元
  return Math.floor(product / 100) + (product % 100 >= 50 ? 1 : 0);
}

function lineAmountText(price, qty) {
  return (lineCents(price, qty) / 100).toFixed(2);
}

function estimatedTotal(picked, priceMap) {
  let cents = 0;
  for (const name of Object.keys(picked)) {
    const qty = parseQty(picked[name]);
    const meta = priceMap[name];
    if (qty === null || !meta) continue;
    cents += lineCents(meta.price, qty);
  }
  return (cents / 100).toFixed(2);
}

// 提交前本地闸门：返回错误文案，空串为通过（服务端 422 之前先拦下明显无效输入）
function validateForSubmit(picked, priceMap) {
  for (const name of Object.keys(picked)) {
    const meta = priceMap[name];
    if (!meta) continue;
    const isUnit = meta.pricing_type === "unit";
    const qty = parseQty(picked[name]);
    if (qty === null) return `请填写「${name}」的${isUnit ? "数量" : "估重"}`;
    if (isUnit && !Number.isInteger(qty)) return `「${name}」按件计价，数量需为整数`;
    if (!isUnit && !/^\d+(\.\d{1,2})?$/.test(String(picked[name]).trim())) return `「${name}」估重最多两位小数`;
  }
  return "";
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

// 上门地址提交闸门：有地址簿用选中项（addressLine 格式），"其他地址"或空簿用手输 trim
const MANUAL_ADDRESS = "manual";

function resolveSubmitAddress(addresses, selected, manualText) {
  const list = addresses || [];
  if (selected !== MANUAL_ADDRESS && list[selected]) {
    return { address: addressLine(list[selected]) };
  }
  const manual = (manualText || "").trim();
  if (!manual) return { error: "请填写上门地址（含联系人与电话）" };
  return { address: manual };
}

module.exports = { togglePick, setQty, buildItems, estimatedTotal, topMovers, lineAmountText, validateForSubmit, resolveSubmitAddress, MANUAL_ADDRESS };
