// 站点信息：小程序各页经 siteOf 读取；app onLaunch 调 loadSite 拉取服务端单例。
// 拉取失败/未拉到时回退 config.SITE 本地常量（键：name/addr/hours；服务端另有 phone）。
const config = require("../config.js");
const { request } = require("./request.js");

let fetchSeq = 0; // 并发拉取序号闸：旧响应不得覆盖新缓存

function siteOf(globalData) {
  return (globalData && globalData.site) || config.SITE;
}

// 拉取站点信息写入 globalData；失败静默回退本地常量（页面继续可用）
async function loadSite(globalData) {
  const seq = ++fetchSeq;
  try {
    const site = await request({ url: "/api/site" });
    if (seq === fetchSeq) globalData.site = site;
    return site;
  } catch (err) {
    console.warn("站点信息加载失败，使用本地配置：", (err && err.statusCode) || err);
    return siteOf(globalData);
  }
}

module.exports = { siteOf, loadSite };
