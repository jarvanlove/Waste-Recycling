const { request } = require("../../utils/request.js");
const { statusMeta, methodLine, timeText, settleMethodText } = require("../../utils/order-view.js");
const { siteOf } = require("../../utils/site.js");

function trimWeight(weight) {
  const n = Number(weight);
  return Number.isFinite(n) ? String(n) : String(weight);
}

Page({
  data: {
    view: null,
    loading: true,
    loadFailed: false,
    cancelling: false,
  },
  onLoad(options) {
    this._id = options && options.id;
  },
  onShow() {
    this.loadOrder();
  },
  loadOrder() {
    if (!this._id) {
      this.setData({ loading: false, loadFailed: true });
      return;
    }
    const seq = (this._reqSeq = (this._reqSeq || 0) + 1);
    this.setData({ loading: true, loadFailed: false });
    request({ url: `/api/orders/${this._id}` })
      .then((order) => {
        if (seq !== this._reqSeq) return;
        const meta = statusMeta(order.status);
        // 进度：已下单 → 已接单（送到站为"到站确认"）→ 已完成；已取消不显示进度
        const reached = { pending: 1, accepted: 2, done: 3 }[order.status] || 0;
        const steps = [
          { label: "已下单", time: timeText(order.created_at) },
          { label: order.type === "dropoff" ? "到站确认" : "已接单", time: "" },
          { label: "已完成", time: "" },
        ].map((s, i) => Object.assign({}, s, { done: i < reached }));
        this.setData({
          view: {
            id: order.id,
            status: order.status,
            statusLabel: meta.label,
            statusCls: meta.cls,
            no: order.order_no,
            method: methodLine(order, siteOf(getApp().globalData).name),
            address: order.address,
            steps,
            cancelled: order.status === "cancelled",
            items: (order.items || []).map((it) => ({
              category_name: it.category_name,
              qtyText: it.pricing_type === "unit" ? `×${it.quantity}` : `${trimWeight(it.weight)}kg`,
              priceText: it.unit_price,
              amount: it.amount,
            })),
            total: order.settled_amount || order.total_estimated,
            settled: !!order.settled_amount,
            settleMethodText: settleMethodText(order.settle_method),
            createdTime: timeText(order.created_at),
          },
          loading: false,
          loadFailed: false,
        });
      })
      .catch(() => {
        if (seq !== this._reqSeq) return;
        this.setData({ view: null, loading: false, loadFailed: true });
      });
  },
  onCancel() {
    if (this.data.cancelling || !this.data.view) return;
    wx.showModal({
      title: "取消订单",
      content: "确定取消这一单吗？",
      confirmColor: "#2F5D3A",
      success: (res) => {
        if (!res.confirm) return;
        this.setData({ cancelling: true });
        request({ url: `/api/orders/${this._id}/cancel`, method: "POST" })
          .then(() => {
            this.setData({ cancelling: false });
            this.loadOrder();
          })
          .catch((err) => {
            this.setData({ cancelling: false });
            const detail = err && err.data && err.data.detail;
            wx.showToast({ title: typeof detail === "string" ? detail : "取消失败", icon: "none" });
          });
      },
    });
  },
});
