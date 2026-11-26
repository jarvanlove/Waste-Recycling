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
      success: (res) => resolve(res.data),
      fail: reject,
    });
  });
}

module.exports = { request };
