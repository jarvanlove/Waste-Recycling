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
    this.setData({ loading: true, loadFailed: false });
    request({ url: "/api/prices/today" })
      .then((data) => {
        this.setData({ groups: groupPrices(data.items || []), loading: false });
      })
      .catch(() => {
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
