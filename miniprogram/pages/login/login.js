const { loginWithWechat, cachedIdentity, ensureLogin, isMock } = require("../../utils/auth.js");
const { request } = require("../../utils/request.js");
const { siteOf } = require("../../utils/site.js");
const config = require("../../config.js");
const { ICONS } = require("../../utils/icons.js");

Page({
  data: {
    icons: ICONS,
    loading: false,
    loginError: "",
    paperPrice: "",
    paperUnit: "kg",
    site: config.SITE,
  },

  onLoad() {
    if (cachedIdentity()) {
      wx.reLaunch({ url: "/pages/home/home" });
      return;
    }
    const app = typeof getApp === "function" ? getApp() : null;
    this.setData({ site: siteOf(app ? app.globalData : null) });
    // 纸板参考价取今日真实价目，拉不到则不显示价格（绝不写死假价格）
    request({ url: "/api/prices/today" })
      .then((res) => {
        const items = (res && res.items) || [];
        const paper = items.find((it) => String(it.category_name || "").indexOf("纸板") !== -1);
        if (!paper) return;
        const n = Number(paper.unit_price);
        if (isFinite(n) && n > 0) {
          this.setData({ paperPrice: n.toFixed(2), paperUnit: paper.unit || "kg" });
        }
      })
      .catch(() => {});
  },

  onLogin() {
    if (this.data.loading) return Promise.resolve();
    this.setData({ loading: true, loginError: "" });
    if (isMock()) {
      // 开发 mock 模式：退出后点登录重新生成 mock 身份回首页
      ensureLogin();
      this.setData({ loading: false });
      wx.reLaunch({ url: "/pages/home/home" });
      return Promise.resolve();
    }
    return loginWithWechat()
      .then(() => {
        this.setData({ loading: false, loginError: "" });
        wx.reLaunch({ url: "/pages/home/home" });
      })
      .catch((err) => {
        const detail = (err && err.data && err.data.detail) || (err && err.message) || "登录未成功，请稍后重试";
        this.setData({ loading: false, loginError: String(detail) });
      });
  },
});
