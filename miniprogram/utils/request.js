const config = require("../config.js");

function request({ url, method = "GET", data }) {
  return new Promise((resolve, reject) => {
    const sentOpenid = wx.getStorageSync("openid") || ""; // F8：记录发请求时的会话版本
    wx.request({
      url: `${config.BASE_URL}${url}`,
      method,
      data,
      header: {
        "Content-Type": "application/json",
        "X-Openid": sentOpenid,
      },
      success: (res) => {
        // 真实模式下 401 = 身份失效：清本地身份并分流登录页（登录页自身不再重定向）
        if (res.statusCode === 401 && config.MOCK_LOGIN !== true) {
          // F8 迟到 401 保护：仅当 storage 身份仍与发请求时一致才清/跳——
          // 旧请求的迟到 401 不得清掉刚登录成功的新身份、再把用户踢回登录页
          if ((wx.getStorageSync("openid") || "") === sentOpenid) {
            wx.removeStorageSync("openid");
            const pages = getCurrentPages();
            const onLogin = pages.length > 0 && pages[pages.length - 1].route === "pages/login/login";
            if (!onLogin) wx.reLaunch({ url: "/pages/login/login" });
          }
        }
        // 4xx/5xx 走 reject，页面能拿到服务端 detail（如 422 校验文案）
        if (res.statusCode >= 400) reject({ statusCode: res.statusCode, data: res.data });
        else resolve(res.data);
      },
      fail: reject,
    });
  });
}

module.exports = { request };
