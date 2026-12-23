// 站点一键拨号与地图导航动作（node 可 mock wx 直测）
// 微信 openLocation 必须有经纬度；站点未配置经纬度时回退复制完整地址并提示去地图粘贴导航，不报错不静默。

function callSitePhone(phone) {
  const p = String(phone || "").trim();
  if (!p) {
    wx.showToast({ title: "站长暂未填写联系电话", icon: "none" });
    return false;
  }
  wx.makePhoneCall({ phoneNumber: p });
  return true;
}

function navigateToSite(site) {
  const s = site || {};
  const lat = Number(s.latitude);
  const lng = Number(s.longitude);
  if (s.latitude != null && s.longitude != null && Number.isFinite(lat) && Number.isFinite(lng)) {
    wx.openLocation({ latitude: lat, longitude: lng, name: s.name || "仓笑", address: s.addr || "" });
    return "map";
  }
  const text = `${s.name || ""} ${s.addr || ""}`.trim();
  if (!text) return "empty";
  wx.setClipboardData({ data: text });
  return "copied";
}

module.exports = { callSitePhone, navigateToSite };
