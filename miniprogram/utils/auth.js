const config = require("../config.js");

// 双模登录（0.13.0）+ 会话凭证（0.14.0，V2 加固）：
// - MOCK 模式（config.MOCK_LOGIN=true，开发期 DevTools）：ensureLogin() 同步生成本机 mock 身份，
//   身份即凭证（mock-xxxx 形态），服务端 mock_login_enabled 闸直通
// - 真实模式（真机/体验版）：登录页按钮触发 loginWithWechat()，code 经服务端 code2session
//   换 {openid, token}；token（HMAC 签名，7 天）是唯一凭证，此后请求只带 Authorization: Bearer
// storage 双键：session_token = 凭证（请求用）；openid = 展示/调试锚（不发请求）
const KEY_TOKEN = "session_token";
const KEY_OPENID = "openid";

function isMock() {
  return config.MOCK_LOGIN === true;
}

// 同步入口：仅 MOCK 模式可调用（app.js onLaunch 依 config 分流，不会误调）
function ensureLogin() {
  let cached = wx.getStorageSync(KEY_TOKEN);
  // 0.14.0 修复轮：缓存凭证必须与当前模式同构——
  // mock 模式下残留的真实签名凭证本地 mock 服务端验不了（空密钥 → 503），见之即清重发
  if (cached && cached.indexOf("mock-") !== 0) {
    clearLogin();
    cached = "";
  }
  if (cached) return cached;
  if (!isMock()) {
    throw new Error("非 MOCK 模式：请经登录页 loginWithWechat 登录");
  }
  // 0.14.0 修复轮：0.13 老客户端只缓存过 openid（mock-xxxx），升级后直接沿用它——
  // 否则换身份会让老用户的订单/地址「凭空消失」
  const legacy = wx.getStorageSync(KEY_OPENID);
  if (legacy && legacy.indexOf("mock-") === 0) {
    wx.setStorageSync(KEY_TOKEN, legacy);
    return legacy;
  }
  const chars = "0123456789abcdefghijklmnopqrstuvwxyz";
  let suffix = "";
  for (let i = 0; i < 8; i += 1) suffix += chars[Math.floor(Math.random() * chars.length)];
  const id = `mock-${suffix}`;
  wx.setStorageSync(KEY_TOKEN, id);
  wx.setStorageSync(KEY_OPENID, id);
  return id;
}

// 真实模式下缓存里残留的 mock- 凭证（F12：mock→real 切换）不得沿用，见之即清
function cachedIdentity() {
  const cached = wx.getStorageSync(KEY_TOKEN);
  if (!cached) return "";
  if (!isMock() && cached.indexOf("mock-") === 0) {
    clearLogin();
    return "";
  }
  return cached;
}

// 真实登录：wx.login → code → POST /api/auth/login → 服务端回执 {openid, token} 落 storage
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
            // F11：异常成功响应（200 但 body 缺 openid/token）必须 reject，否则 Promise 挂死、页面卡在「登录中」
            const body = r.data || {};
            if (!body.openid || !body.token) {
              reject(new Error("登录响应异常，请重试"));
              return;
            }
            // 0.14.0 修复轮：双键写入必须原子成对——第二次写抛错（如配额满）时
            // 清掉第一次写的 token 再 reject，否则下次启动会把半写状态当完整登录
            try {
              wx.setStorageSync(KEY_TOKEN, body.token);
              wx.setStorageSync(KEY_OPENID, body.openid);
            } catch (storageErr) {
              clearLogin();
              reject(new Error("登录状态保存失败，请重试"));
              return;
            }
            resolve(body.openid);
          },
          fail: reject,
        });
      },
      fail: reject,
    });
  });
}

function clearLogin() {
  wx.removeStorageSync(KEY_TOKEN);
  wx.removeStorageSync(KEY_OPENID);
}

module.exports = { ensureLogin, loginWithWechat, clearLogin, isMock, cachedIdentity };
