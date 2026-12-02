const config = require("../config.js");

// 首次使用即生成并持久化本机 mock 身份（每台装机一个，互不共享订单历史）；
// 真实微信登录接入后替换此实现。
function ensureLogin() {
  const cached = wx.getStorageSync("openid");
  if (cached) return cached;
  if (config.MOCK_LOGIN !== true) {
    throw new Error("真实微信登录未配置：请设置 appid 或开启 MOCK_LOGIN");
  }
  const chars = "0123456789abcdefghijklmnopqrstuvwxyz";
  let suffix = "";
  for (let i = 0; i < 8; i += 1) suffix += chars[Math.floor(Math.random() * chars.length)];
  const id = `mock-${suffix}`;
  wx.setStorageSync("openid", id);
  return id;
}

module.exports = { ensureLogin };
