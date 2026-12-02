const { request } = require("../../utils/request.js");
const { groupPrices } = require("../../utils/group-prices.js");

Page({
  data: {
    groups: [],
    loading: true,
    loadFailed: false,
  },
  onShow() {
    this.loadPrices();
  },
  loadPrices() {
    // 递增序号：只有最新一次请求允许更新页面，旧请求的结果一律丢弃
    const seq = (this._reqSeq = (this._reqSeq || 0) + 1);
    this.setData({ loading: true, loadFailed: false });
    request({ url: "/api/prices/today" })
      .then((data) => {
        if (seq !== this._reqSeq) return;
        this.setData({ groups: groupPrices(data.items || []), loading: false, loadFailed: false });
      })
      .catch(() => {
        if (seq !== this._reqSeq) return;
        this.setData({ groups: [], loading: false, loadFailed: true });
      });
  },
  goSell() {
    wx.navigateTo({ url: "/pages/sell/sell" });
  },
  goAsk() {
    wx.navigateTo({ url: "/pages/ask/ask" });
  },
});
