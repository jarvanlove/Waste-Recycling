const config = require("../config.js");
const { clearLogin } = require("./auth");

// 0.14.0（V2 加固）：身份凭证统一走 Authorization: Bearer <token>（X-Openid 直传已移除）。
// 401 清理收口到 auth.clearLogin：双键的所有写/删由 auth.js 单点拥有（修复轮 A5）。
const MOCK_401_MSG = "本地 Mock 身份与服务端 MOCK_LOGIN_ENABLED 不一致，请检查配置";

function buildUrl(url, method, data) {
  if ((method || "GET").toUpperCase() !== "GET" || !data || typeof data !== "object") return url;
  const pairs = [];
  for (const key of Object.keys(data)) {
    const v = data[key];
    if (v === undefined || v === null || v === "") continue;
    pairs.push(`${encodeURIComponent(key)}=${encodeURIComponent(v)}`);
  }
  if (!pairs.length) return url;
  return `${url}${url.indexOf("?") >= 0 ? "&" : "?"}${pairs.join("&")}`;
}

function request({ url, method = "GET", data }) {
  return new Promise((resolve, reject) => {
    const sentToken = wx.getStorageSync("session_token") || ""; // F8：记录发请求时的会话版本
    wx.request({
      url: `${config.BASE_URL}${buildUrl(url, method, data)}`,
      method,
      data,
      header: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${sentToken}`,
      },
      success: (res) => {
        if (res.statusCode === 401 && config.MOCK_LOGIN === true) {
          // mock 模式 401：本地 mock 凭证未被服务端放行（如 MOCK_LOGIN_ENABLED 未开）。
          // 清掉失效 mock token 让 ensureLogin 下次重发，并给明确中文原因而非静默「加载失败」。
          if ((wx.getStorageSync("session_token") || "") === sentToken && sentToken.indexOf("mock-") === 0) {
            clearLogin();
          }
          reject({ statusCode: 401, message: MOCK_401_MSG, data: { detail: MOCK_401_MSG } });
          return;
        }
        // 真实模式下 401 = 凭证失效：清本地身份并分流登录页（登录页自身不再重定向）
        if (res.statusCode === 401 && config.MOCK_LOGIN !== true) {
          // F8 迟到 401 保护：仅当 storage 凭证仍与发请求时一致才清/跳
          if ((wx.getStorageSync("session_token") || "") === sentToken) {
            clearLogin();
            const pages = getCurrentPages();
            const onLogin = pages.length > 0 && pages[pages.length - 1].route === "pages/login/login";
            if (!onLogin) wx.reLaunch({ url: "/pages/login/login" });
          }
        }
        if (res.statusCode >= 400) reject({ statusCode: res.statusCode, data: res.data });
        else resolve(res.data);
      },
      fail: reject,
    });
  });
}

module.exports = { request, MOCK_401_MSG };
