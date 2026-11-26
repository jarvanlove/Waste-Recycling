const config = require("./config.js");

App({
  globalData: {
    baseUrl: config.BASE_URL,
    openid: "",
  },
  onLaunch() {
    // 骨架阶段不自动登录；页面按需调用 utils/auth.js login()
  },
});
