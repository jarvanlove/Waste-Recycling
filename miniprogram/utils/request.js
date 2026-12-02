const config = require("../config.js");

function request({ url, method = "GET", data }) {
  return new Promise((resolve, reject) => {
    wx.request({
      url: `${config.BASE_URL}${url}`,
      method,
      data,
      header: {
        "Content-Type": "application/json",
        "X-Openid": wx.getStorageSync("openid") || "",
      },
      success: (res) => {
        // 4xx/5xx 走 reject，页面能拿到服务端 detail（如 422 校验文案）
        if (res.statusCode >= 400) reject({ statusCode: res.statusCode, data: res.data });
        else resolve(res.data);
      },
      fail: reject,
    });
  });
}

module.exports = { request };
