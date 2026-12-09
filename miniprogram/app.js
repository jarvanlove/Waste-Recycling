const config = require("./config.js");
const { ensureLogin, isMock, cachedIdentity } = require("./utils/auth.js");
const { loadSite } = require("./utils/site.js");

App({
  globalData: {
    baseUrl: config.BASE_URL,
    session: "", // 0.14.0：登录凭证（mock-xxxx 或 HMAC token），仅 app.js 自用；页面不读
    site: null, // onLaunch 拉取 /api/site 后填充；页面经 utils/site.js siteOf 回退本地常量
  },
  onLaunch() {
    try {
      if (isMock()) {
        // 开发期 DevTools：同步 mock 身份（mock- 形态即凭证），秒进
        this.globalData.session = ensureLogin();
      } else {
        // 真实模式：cachedIdentity 会清掉 mock→real 切换残留的 mock- 凭证（F12）
        this.globalData.session = cachedIdentity();
        if (!this.globalData.session) {
          // 真实模式无凭证：不阻塞首屏渲染，直接分流登录页（登录动作集中在登录页按钮）
          wx.reLaunch({ url: "/pages/login/login" });
        }
      }
    } catch (err) {
      console.warn("登录初始化失败：", err && err.message);
    }
    loadSite(this.globalData); // 异步：不阻塞首屏，失败回退 config.SITE
  },
});
