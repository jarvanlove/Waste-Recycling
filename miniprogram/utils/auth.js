const config = require("../config.js");

// 双模登录（0.13.0）：
// - MOCK 模式（config.MOCK_LOGIN=true，开发期 DevTools）：ensureLogin() 同步生成本机 mock 身份
// - 真实模式（真机/体验版）：登录页按钮触发 loginWithWechat()，code 经服务端 code2session 换 openid
function isMock() {
  return config.MOCK_LOGIN === true;
}

// 同步入口：仅 MOCK 模式可调用（app.js onLaunch 依 config 分流，不会误调）
function ensureLogin() {
  const cached = wx.getStorageSync("openid");
  if (cached) return cached;
  if (!isMock()) {
    throw new Error("非 MOCK 模式：请经登录页 loginWithWechat 登录");
  }
  const chars = "0123456789abcdefghijklmnopqrstuvwxyz";
  let suffix = "";
  for (let i = 0; i < 8; i += 1) suffix += chars[Math.floor(Math.random() * chars.length)];
  const id = `mock-${suffix}`;
  wx.setStorageSync("openid", id);
  return id;
}

// 真实模式下缓存里残留的 mock- 身份（F12：mock→real 切换）不得沿用，见之即清
function cachedIdentity() {
  const cached = wx.getStorageSync("openid");
  if (!cached) return "";
  if (!isMock() && cached.indexOf("mock-") === 0) {
    wx.removeStorageSync("openid");
    return "";
  }
  return cached;
}

// 真实登录：wx.login → code → POST /api/auth/login → 服务端回执的 openid 落 storage
function loginWithWechat() {
  return new Promise((resolve, reject) => {
    wx.login({
      success: (res) => {
        if (!res.code) {
          reject(new Error("wx.login 未返回 code"));
          return;
        }
        wx.request({
          url: `${config.BASE_URL}/api/auth/login`,
          method: "POST",
          data: { code: res.code },
          header: { "Content-Type": "application/json" },
          success: (r) => {
            if (r.statusCode >= 400) {
              reject(new Error((r.data && r.data.detail) || "登录失败，请重试"));
              return;
            }
            // F11：异常成功响应（200 但 body 为 null/缺 openid）必须 reject，否则 Promise 挂死、页面卡在「登录中」
            const openid = r.data && r.data.openid;
            if (!openid) {
              reject(new Error("登录响应异常，请重试"));
              return;
            }
            wx.setStorageSync("openid", openid);
            resolve(openid);
          },
          fail: reject,
        });
      },
      fail: reject,
    });
  });
}

function clearLogin() {
  wx.removeStorageSync("openid");
}

module.exports = { ensureLogin, loginWithWechat, clearLogin, isMock, cachedIdentity };
