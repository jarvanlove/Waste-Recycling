// 微信订阅消息授权封装（0.25.0）：模板 ID 从服务端 /api/site 下发，仅非空模板参与授权。
// 注意微信规则：wx.requestSubscribeMessage 必须在用户 tap 回调同步栈中直接调用，不可放 setTimeout/异步回调后。
const requestMod = require("./request.js");

function getTemplateIds(site) {
  const s = site || {};
  const raw = [s.wechat_tpl_accept, s.wechat_tpl_reslot, s.wechat_tpl_done];
  const out = [];
  for (const id of raw) {
    if (typeof id === "string" && id.trim() && out.indexOf(id.trim()) < 0) out.push(id.trim());
  }
  return out;
}

function siteFor(globalData) {
  const gd = globalData || (typeof getApp === "function" && getApp() ? getApp().globalData : null) || {};
  return gd.site || {};
}

function requestSubscribe(options) {
  const opts = options || {};
  const wxObj = opts.wxObj || wx;
  const tmplIds = getTemplateIds(opts.site || siteFor(opts.globalData));
  if (tmplIds.length === 0) {
    return Promise.resolve({ subscribed: 0, reason: "unavailable" });
  }
  return new Promise((resolve) => {
    wxObj.requestSubscribeMessage({
      tmplIds,
      success: (res) => {
        const map = res || {};
        let accepted = 0;
        for (const id of tmplIds) {
          if (map[id] === "accept") accepted += 1;
        }
        const done = () => resolve({ subscribed: accepted, reason: accepted > 0 ? "ok" : "declined" });
        if (accepted === 0) { done(); return; }
        const reqFn = opts.requestFn || ((o) => requestMod.request(o));
        Promise.resolve(reqFn({
          url: "/api/notify/subscribe",
          method: "POST",
          data: { results: map },
        })).then(done).catch(done);
      },
      fail: () => resolve({ subscribed: 0, reason: "fail" }),
    });
  });
}

module.exports = { getTemplateIds, requestSubscribe };
