const { request } = require("../../utils/request.js");
const { groupPrices } = require("../../utils/group-prices.js");

const WEEKDAYS = ["日", "一", "二", "三", "四", "五", "六"];

Page({
  data: {
    allGroups: [],
    groups: [],
    tabs: ["全部"],
    activeTab: "全部",
    dateText: "",
    sectionDate: "",
    badgeText: "",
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
        const allGroups = groupPrices(data.items || []);
        const eff = data.effective_date ? new Date(`${data.effective_date}T00:00:00`) : null;
        const effLabel = eff ? `${eff.getMonth() + 1}月${eff.getDate()}日` : "";
        this.setData({
          allGroups,
          groups: allGroups,
          tabs: ["全部"].concat(allGroups.map((g) => g.parent_name)),
          activeTab: "全部",
          dateText: effLabel ? `今日价 ${effLabel}` : "",
          sectionDate: eff ? `${effLabel}（周${WEEKDAYS[eff.getDay()]}）` : "",
          // 原型徽记为"示例价目"；真实态：今日已更新 / 沿用昨日价目
          badgeText: data.effective_date && data.effective_date === data.date ? "今日已更新" : "沿用昨日价目",
          loading: false,
          loadFailed: false,
        });
      })
      .catch(() => {
        if (seq !== this._reqSeq) return;
        this.setData({ allGroups: [], groups: [], tabs: ["全部"], loading: false, loadFailed: true });
      });
  },
  onTab(e) {
    const tab = e.currentTarget.dataset.tab;
    const groups = tab === "全部"
      ? this.data.allGroups
      : this.data.allGroups.filter((g) => g.parent_name === tab);
    this.setData({ activeTab: tab, groups });
  },
  goSellDoor() {
    wx.navigateTo({ url: "/pages/sell/sell?mode=door" });
  },
  goSellStation() {
    wx.navigateTo({ url: "/pages/sell/sell?mode=station" });
  },
  goAsk() {
    wx.navigateTo({ url: "/pages/ask/ask" });
  },
});
