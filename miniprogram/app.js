const config = require("./config.js");
const { ensureLogin } = require("./utils/auth.js");
const { loadSite } = require("./utils/site.js");

App({
  globalData: {
    baseUrl: config.BASE_URL,
    openid: "",
    site: null, // onLaunch 拉取 /api/site 后填充；页面经 utils/site.js siteOf 回退本地常量
  },
  onLaunch() {
    try {
      this.globalData.openid = ensureLogin();
    } catch (err) {
      console.warn("登录初始化失败：", err && err.message);
    }
    loadSite(this.globalData); // 异步：不阻塞首屏，失败回退 config.SITE
  },
});
