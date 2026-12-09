const config = require("../config.js");
const { clearLogin } = require("./auth");

// 0.14.0（V2 加固）：身份凭证统一走 Authorization: Bearer <token>（X-Openid 直传已移除）。
// token 来源：真实登录回执 / MOCK 模式的 mock-xxxx（服务端闸直通）。
// 401 清理收口到 auth.clearLogin：双键的所有写/删由 auth.js 单点拥有（修复轮 A5）。
function request({ url, method = "GET", data }) {
  return new Promise((resolve, reject) => {
    const sentToken = wx.getStorageSync("session_token") || ""; // F8：记录发请求时的会话版本
    wx.request({
      url: `${config.BASE_URL}${url}`,
      method,
      data,
      header: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${sentToken}`,
      },
      success: (res) => {
        // 真实模式下 401 = 凭证失效：清本地身份并分流登录页（登录页自身不再重定向）
        if (res.statusCode === 401 && config.MOCK_LOGIN !== true) {
          // F8 迟到 401 保护：仅当 storage 凭证仍与发请求时一致才清/跳——
          // 旧请求的迟到 401 不得清掉刚登录成功的新凭证、再把用户踢回登录页
          if ((wx.getStorageSync("session_token") || "") === sentToken) {
            clearLogin();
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
