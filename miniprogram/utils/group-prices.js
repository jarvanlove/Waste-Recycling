// 今日价目按大类分组；parent_name 为 null 归入"其他"
function groupPrices(items) {
  const order = [];
  const byParent = {};
  for (const item of items || []) {
    const parent = item.parent_name || "其他";
    if (!byParent[parent]) {
      byParent[parent] = [];
      order.push(parent);
    }
    byParent[parent].push(item);
  }
  return order.map((parent_name) => ({ parent_name, items: byParent[parent_name] }));
}

module.exports = { groupPrices };
