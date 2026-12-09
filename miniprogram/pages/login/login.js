const { loginWithWechat, cachedIdentity } = require("../../utils/auth.js");

// 真实微信登录页（0.13.0）：仅非 MOCK 模式可达（app.js 分流 + request 401 兜底）
Page({
  data: { loading: false },

  onLoad() {
    // 已有有效身份（如退出重进）：直接回首页，不滞留登录页；
    // cachedIdentity 会清掉 mock→real 切换残留的 mock- 身份（F12），清理后停留本页
    if (cachedIdentity()) {
      wx.reLaunch({ url: "/pages/home/home" });
    }
  },

  onLogin() {
    if (this.data.loading) return Promise.resolve();
    this.setData({ loading: true });
    // 返回 Promise：便于测试 await 完整链路（真机环境无副作用）
    return loginWithWechat()
      .then(() => {
        this.setData({ loading: false });
        wx.reLaunch({ url: "/pages/home/home" });
      })
      .catch((err) => {
        this.setData({ loading: false });
        wx.showToast({ title: (err && err.message) || "登录失败，请重试", icon: "none" });
      });
  },
});
