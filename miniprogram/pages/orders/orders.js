const { request } = require("../../utils/request.js");
const { groupByStatus, summaryLine, methodLine, statusMeta, timeText, amountView } = require("../../utils/order-view.js");
const { siteOf } = require("../../utils/site.js");

Page({
  data: {
    groups: [],
    empty: false,
    loading: true,
    loadFailed: false,
  },
  onShow() {
    this.loadOrders();
  },
  loadOrders() {
    // 递增序号：只有最新一次请求允许更新页面
    const seq = (this._reqSeq = (this._reqSeq || 0) + 1);
    this.setData({ loading: true, loadFailed: false });
    request({ url: "/api/orders/mine" })
      .then((data) => {
        if (seq !== this._reqSeq) return;
        // 原型：列表只展示进行中的单，已取消不显示
        const live = (data.items || []).filter((o) => o.status !== "cancelled");
        const groups = groupByStatus(live).map((g) =>
          Object.assign({}, g, {
            orders: g.orders.map((o) => {
              const meta = statusMeta(o.status);
              return {
                id: o.id,
                status: o.status,
                statusLabel: meta.label,
                statusCls: meta.cls,
                no: o.order_no,
                time: timeText(o.created_at),
                summary: summaryLine(o),
                method: methodLine(o, siteOf(getApp().globalData).name),
                total: amountView(o).value,
                amountLabel: amountView(o).label,  // 有结算记录为实付，否则预估
              };
            }),
          })
        );
        this.setData({ groups, empty: live.length === 0, loading: false, loadFailed: false });
      })
      .catch(() => {
        if (seq !== this._reqSeq) return;
        this.setData({ groups: [], empty: false, loading: false, loadFailed: true });
      });
  },
  goSell() {
    wx.navigateTo({ url: "/pages/sell/sell" });
  },
  onOpen(e) {
    wx.navigateTo({ url: `/pages/order-detail/order-detail?id=${e.currentTarget.dataset.id}` });
  },
  onCancel(e) {
    const id = e.currentTarget.dataset.id;
    wx.showModal({
      title: "取消订单",
      content: "确定取消这一单吗？",
      confirmColor: "#2F5D3A",
      success: (res) => {
        if (!res.confirm) return;
        request({ url: `/api/orders/${id}/cancel`, method: "POST" })
          .then(() => this.loadOrders())
          .catch((err) => {
            const detail = err && err.data && err.data.detail;
            wx.showToast({ title: typeof detail === "string" ? detail : "取消失败", icon: "none" });
          });
      },
    });
  },
});
