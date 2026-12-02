const config = require("./config.js");
const { ensureLogin } = require("./utils/auth.js");

App({
  globalData: {
    baseUrl: config.BASE_URL,
    openid: "",
  },
  onLaunch() {
    try {
      this.globalData.openid = ensureLogin();
    } catch (err) {
      console.warn("登录初始化失败：", err && err.message);
    }
  },
});
