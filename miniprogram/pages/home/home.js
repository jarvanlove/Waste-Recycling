const { request } = require("../../utils/request.js");
const { groupPrices } = require("../../utils/group-prices.js");
const { siteOf } = require("../../utils/site.js");
const { callSitePhone, navigateToSite } = require("../../utils/site-actions.js");
const { ICONS } = require("../../utils/icons.js");
const config = require("../../config.js");

function flattenItems(groups) {
  const out = [];
  (groups || []).forEach((g) => (g.items || []).forEach((it) => out.push(it)));
  return out;
}

function hoursShort(site) {
  const h = (site && site.hours) || "";
  const m = h.match(/\d{1,2}:\d{2}\s*[–—-]\s*\d{1,2}:\d{2}/);
  return m ? m[0].replace(/\s+/g, "") : h;
}

Page({
  data: {
    icons: ICONS,
    site: config.SITE,
    siteInitial: "仓",
    hoursShort: "8:30–19:30",
    allGroups: [],
    groups: [],
    flatItems: [],
    visibleItems: [],
    expanded: false,
    totalCount: 0,
    tabs: ["全部"],
    activeTab: "全部",
    badgeText: "",
    loading: true,
    loadFailed: false,
  },

  onShow() {
    const app = typeof getApp === "function" ? getApp() : null;
    const site = siteOf(app ? app.globalData : null);
    this.setData({
      site,
      siteInitial: Array.from((site && site.name) || "仓")[0] || "仓",
      hoursShort: hoursShort(site),
    });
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
        let badgeText = "";
        if (data.effective_date) {
          const parts = String(data.effective_date).split("-").map(Number);
          const effLabel = parts.length === 3 ? `${parts[1]}月${parts[2]}日` : data.effective_date;
          badgeText = data.effective_date === data.date ? `${effLabel} 已更新` : `沿用 ${effLabel} 价目`;
        }
        const tab = this.data.activeTab;
        const groups = tab === "全部" ? allGroups : allGroups.filter((g) => g.parent_name === tab);
        const flat = flattenItems(groups);
        const showAll = this.data.expanded || tab !== "全部";
        this.setData({
          allGroups,
          groups,
          flatItems: flat,
          visibleItems: showAll ? flat : flat.slice(0, 6),
          totalCount: flat.length,
          tabs: ["全部"].concat(allGroups.map((g) => g.parent_name)),
          badgeText,
          loading: false,
          loadFailed: false,
        });
      })
      .catch(() => {
        if (seq !== this._reqSeq) return;
        this.setData({ allGroups: [], groups: [], flatItems: [], tabs: ["全部"], loading: false, loadFailed: true });
      });
  },

  onTab(e) {
    const tab = e.currentTarget.dataset.tab;
    const groups = tab === "全部"
      ? this.data.allGroups
      : this.data.allGroups.filter((g) => g.parent_name === tab);
    const flat = flattenItems(groups);
    this.setData({
      activeTab: tab,
      groups,
      flatItems: flat,
      expanded: false,
      visibleItems: tab === "全部" ? flat.slice(0, 6) : flat,
      totalCount: flat.length,
    });
  },

  onToggleExpand() {
    const expanded = !this.data.expanded;
    this.setData({
      expanded,
      visibleItems: expanded || this.data.activeTab !== "全部" ? this.data.flatItems : this.data.flatItems.slice(0, 6),
    });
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
  onCallSite() {
    callSitePhone(this.data.site && this.data.site.phone);
  },
  onNavSite() {
    navigateToSite(this.data.site);
  },
});
