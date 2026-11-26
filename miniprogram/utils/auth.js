const config = require("../config.js");

function login() {
  return new Promise((resolve, reject) => {
    if (config.MOCK_LOGIN === true) {
      wx.setStorageSync("openid", "mock-openid-001");
      resolve("mock-openid-001");
      return;
    }
    reject(new Error("真实微信登录未配置：请设置 appid 或开启 MOCK_LOGIN"));
  });
}

module.exports = { login };
