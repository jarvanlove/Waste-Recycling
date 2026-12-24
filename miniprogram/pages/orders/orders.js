const { request } = require("../../utils/request.js");
const { statusMeta, statusBadgeCls, typeLabel, bookingLine, summaryRich, amountView, timeText } = require("../../utils/order-view.js");
const { ICONS } = require("../../utils/icons.js");

const TABS = [
  { key: "all", label: "全部" },
  { key: "ongoing", label: "进行中" },
  { key: "done", label: "已完成" },
  { key: "cancelled", label: "已取消" },
];

function mdOf(iso) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return `${d.getMonth() + 1}月${d.getDate()}日`;
}

function money2(v) {
  const n = Number(v);
  return Number.isFinite(n) ? n.toFixed(2) : String(v || "0.00");
}

function toCard(o) {
  const amt = amountView(o);
  const isCancel = o.status === "cancelled";
  let bookLine = bookingLine(o);
  if (o.status === "done" && (o.settled_at || o.done_at)) bookLine = `${mdOf(o.settled_at || o.done_at)}结算　按称重当日价目`;
  if (isCancel) bookLine = `${mdOf(o.cancelled_at || o.created_at)}取消`;
  return {
    id: o.id,
    status: o.status,
    statusLabel: statusMeta(o.status).label,
    badgeCls: statusBadgeCls(o.status),
    typeText: typeLabel(o),
    summary: summaryRich(o),
    bookLine,
    no: o.order_no,
    hasAmount: !isCancel && !(o.estimate_pending && !o.settled_amount && Number(o.total_estimated || 0) === 0),
    amountLabel: o.status === "done" && amt.value != null ? "实付" : amt.label,
    amountText: amt.value != null ? money2(amt.value) : "",
    isCancel,
    isDone: o.status === "done",
    canCancel: o.status === "pending",
    settleNote: Number(o.discount_amount || 0) > 0 ? `抹零 ¥${Number(o.discount_amount).toFixed(2)}` : "",
  };
}

Page({
  data: {
    icons: ICONS,
    tabs: TABS,
    activeTab: "all",
    ongoingCount: 0,
    list: [],
    total: 0,
    hasMore: false,
    empty: false,
    loading: true,
    loadingMore: false,
    loadFailed: false,
  },

  onShow() {
    this._page = 1;
    this.loadOrders();
    this.loadOngoingCount();
  },

  loadOngoingCount() {
    request({ url: "/api/orders/mine", data: { status: "ongoing", page: 1, page_size: 1 } })
      .then((body) => {
        if (body && body.total != null) this.setData({ ongoingCount: body.total });
      })
      .catch(() => {});
  },

  loadOrders() {
    const seq = (this._reqSeq = (this._reqSeq || 0) + 1);
    this._page = 1;
    this.setData({ loading: true, loadFailed: false });
    return request({
      url: "/api/orders/mine",
      data: { status: this.data.activeTab, page: 1, page_size: 20 },
    })
      .then((data) => {
        if (seq !== this._reqSeq) return;
        const items = data.items || [];
        const total = data.total != null ? data.total : items.length;
        this.setData({
          list: items.map(toCard),
          total,
          hasMore: items.length < total,
          empty: items.length === 0,
          loading: false,
          loadFailed: false,
        });
      })
      .catch(() => {
        if (seq !== this._reqSeq) return;
        this.setData({ list: [], total: 0, hasMore: false, empty: false, loading: false, loadFailed: true });
      });
  },

  onReachBottom() {
    if (this.data.loading || this.data.loadingMore || !this.data.hasMore) return Promise.resolve();
    const nextPage = (this._page || 1) + 1;
    this.setData({ loadingMore: true });
    return request({
      url: "/api/orders/mine",
      data: { status: this.data.activeTab, page: nextPage, page_size: 20 },
    })
      .then((data) => {
        this._page = nextPage;
        const more = (data.items || []).map(toCard);
        const list = this.data.list.concat(more);
        const total = data.total != null ? data.total : list.length;
        this.setData({ list, total, hasMore: list.length < total, loadingMore: false });
      })
      .catch(() => this.setData({ loadingMore: false }));
  },

  onTab(e) {
    const tab = e.currentTarget.dataset.tab;
    if (!tab || tab === this.data.activeTab) return;
    this.setData({ activeTab: tab, list: [], empty: false });
    this.loadOrders();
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
          .then(() => {
            this.loadOrders();
            this.loadOngoingCount();
          })
          .catch((err) => {
            const detail = err && err.data && err.data.detail;
            if (typeof wx.showToast === "function") {
              wx.showToast({ title: typeof detail === "string" ? detail : "取消失败，请稍后重试", icon: "none" });
            }
          });
      },
    });
  },
});
