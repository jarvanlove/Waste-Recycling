// 电子结算单图片纯布局 + canvas 2d 指令执行（0.23.0 刀 3）
// 纯函数 buildReceiptModel / layoutReceipt 不依赖 wx，node 可直测；drawReceiptOps 只调标准 canvas 2d 方法。
const { settleMethodText } = require("./order-view.js");

const RECEIPT_WIDTH = 750;
const INK = "#1A1A18";
const MUTED = "#55534C";
const LINE = "#BBBBB5";

function _pad2(n) { return String(n).padStart(2, "0"); }

function fullTimeText(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return `${d.getFullYear()}-${_pad2(d.getMonth() + 1)}-${_pad2(d.getDate())} ${_pad2(d.getHours())}:${_pad2(d.getMinutes())}`;
}

function buildReceiptModel(order, site) {
  const o = order || {};
  const s = site || {};
  const items = o.items || [];
  const gross = o.gross_amount != null ? Number(o.gross_amount) : items.reduce((acc, it) => acc + (Number(it.amount) || 0), 0);
  const disc = Number(o.discount_amount || 0);
  const paid = o.settled_amount != null ? o.settled_amount : o.total_estimated;
  return {
    title: "仓 笑",
    subtitle: `电子结算单（${o.order_no || ""}）`,
    rows: items.map((it) => {
      const unit = it.unit || (it.pricing_type === "unit" ? "台" : "kg");
      const qtyNum = Number(it.pricing_type === "unit" ? it.quantity : it.weight);
      const qty = Number.isFinite(qtyNum) ? String(qtyNum) : String(it.weight || it.quantity || "");
      return {
        name: `${it.category_name} ${qty}${unit} × ${Number(it.unit_price || 0).toFixed(2)}`,
        amount: Number(it.amount || 0).toFixed(2),
      };
    }),
    grossText: `¥${gross.toFixed(2)}`,
    discountText: disc > 0 ? `-¥${disc.toFixed(2)}` : "",
    settledText: `¥${Number(paid || 0).toFixed(2)}`,
    methodText: settleMethodText(o.settle_method) || "线下结算",
    timeText: fullTimeText(o.settled_at || o.done_at),
    addrText: s.addr || "",
    footerLines: [
      s.name ? `${s.name}　${s.addr || ""}`.trim() : (s.addr || ""),
      s.phone ? `联系电话：${s.phone}` : "",
      "线下结算凭证 · 按称重当日价目结算",
    ].filter(Boolean),
  };
}

// 把文本排成自上而下不重叠的绘制指令序列（画布高度随明细行数自适应）
function layoutReceipt(model, width) {
  const W = width || RECEIPT_WIDTH;
  const padX = 44;
  const ops = [];
  let y = 84;
  const text = (str, x, size, bold, color, align, family) => {
    if (!str) return;
    ops.push({ type: "text", text: String(str), x, y, size, bold: !!bold, color: color || INK, align: align || "left", family: family || "sans" });
  };
  const dash = () => {
    ops.push({ type: "dashLine", x1: padX, x2: W - padX, y, color: LINE });
  };
  const solid = () => {
    ops.push({ type: "dashLine", x1: padX, x2: W - padX, y, color: "#E5E5DF", dash: false });
  };
  const rowPair = (left, right, size, boldLeft, color, rightFamily) => {
    text(left, padX, size, boldLeft, color || INK, "left", "sans");
    text(right, W - padX, size, true, color || INK, "right", rightFamily || "serif");
  };

  text(model.title, W / 2, 46, true, INK, "center", "sans");
  y += 40;
  text(model.subtitle, W / 2, 24, false, MUTED, "center", "sans");
  y += 40;
  dash();
  y += 44;
  model.rows.forEach((r) => {
    rowPair(r.name, r.amount, 28, false, INK);
    y += 46;
  });
  y += 10;
  dash();
  y += 40;
  rowPair(`明细原价`, model.grossText, 26, false, MUTED);
  y += 40;
  if (model.discountText) {
    rowPair("现场抹零优惠", model.discountText, 26, false, "#86651D");
    y += 40;
  }
  y += 8;
  solid();
  y += 48;
  rowPair(`实付金额（${model.methodText}）`, model.settledText, 34, true, INK);
  // 实付金额更大字号微调该行 y 间距
  ops[ops.length - 1].size = 46;
  y += 58;
  dash();
  y += 38;
  text(model.timeText, padX, 24, false, MUTED, "left", "sans");
  y += 42;
  model.footerLines.forEach((line) => {
    text(line, W / 2, 24, false, MUTED, "center", "sans");
    y += 40;
  });
  return { width: W, height: y + 30, ops };
}

function drawReceiptOps(ctx, layout) {
  ctx.fillStyle = "#FFFFFF";
  ctx.fillRect(0, 0, layout.width, layout.height);
  for (const op of layout.ops) {
    if (op.type === "text") {
      ctx.font = `${op.bold ? "bold " : ""}${op.size}px ${op.family === "serif" ? '"Noto Serif SC", Georgia, serif' : '"Noto Sans SC", sans-serif'}`;
      ctx.fillStyle = op.color;
      ctx.textAlign = op.align;
      ctx.fillText(op.text, op.x, op.y);
    } else if (op.type === "dashLine") {
      ctx.strokeStyle = op.color;
      ctx.lineWidth = 2;
      ctx.beginPath();
      if (typeof ctx.setLineDash === "function") ctx.setLineDash(op.dash === false ? [] : [8, 8]);
      ctx.moveTo(op.x1, op.y);
      ctx.lineTo(op.x2, op.y);
      ctx.stroke();
      if (typeof ctx.setLineDash === "function") ctx.setLineDash([]);
    }
  }
}

module.exports = { RECEIPT_WIDTH, buildReceiptModel, layoutReceipt, drawReceiptOps };
