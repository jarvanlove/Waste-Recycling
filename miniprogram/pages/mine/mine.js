const { request } = require("../../utils/request.js");
const { buildSettleRecords } = require("../../utils/mine-view.js");
const { buildCreditView } = require("../../utils/credit-view.js");
const { formatPhoneDisplay, addressFieldsFromBook } = require("../../utils/order-form.js");
const { callSitePhone, navigateToSite } = require("../../utils/site-actions.js");
const { clearLogin } = require("../../utils/auth.js");
const { loadSite } = require("../../utils/site.js");
const { ICONS } = require("../../utils/icons.js");
const config = require("../../config.js");

function contactLineOf(a) {
  const f = addressFieldsFromBook(a || {});
  const parts = [];
  if (f.contact_name) parts.push(f.contact_name);
  if (f.phone) parts.push(formatPhoneDisplay(f.phone));
  return parts.length ? parts.join("　") : (a.contact || "");
}

Page({
  data: {
    icons: ICONS,
    site: config.SITE,
    hoursShort: "8:30–19:30",
    profile: { nickname: "", phone: "" },
    displayName: "微信用户",
    avatarText: "仓",
    phoneText: "",
    editingProfile: false,
    savingProfile: false,
    profileMsg: "",
    profileForm: { nickname: "", phone: "" },
    addresses: [],
    addressViews: [],
    records: [],
    loadFailed: false,
    recFailed: false,
    credit: { balance: "0.00", balanceText: "¥0.00", hasDebt: false, records: [] },
    creditOpen: false,
    creditFailed: false,
    adding: false,
    editingId: null,
    saving: false,
    msg: "",
    formMsgOk: false,
    form: { tag: "", text: "", contact_name: "", phone: "" },
    hint: "",
  },

  onShow() {
    const app = typeof getApp === "function" ? getApp() : null;
    loadSite(app ? app.globalData : {}).then((site) => {
      const h = (site.hours || "").match(/\d{1,2}:\d{2}\s*[–—-]\s*\d{1,2}:\d{2}/);
      this.setData({
        site,
        hoursShort: h ? h[0].replace(/\s+/g, "") : site.hours,
        avatarText: this.data.profile.nickname ? Array.from(this.data.profile.nickname)[0] : (Array.from(site.name || "仓")[0] || "仓"),
      });
    });
    this.loadProfile();
    this.loadAddresses();
    this.loadRecords();
    this.loadCredit();
  },

  loadCredit() {
    const seq = (this._creditSeq = (this._creditSeq || 0) + 1);
    return request({ url: "/api/credits/mine" })
      .then((body) => {
        if (seq !== this._creditSeq) return;
        this.setData({ credit: buildCreditView(body), creditFailed: false });
      })
      .catch(() => {
        if (seq !== this._creditSeq) return;
        this.setData({ creditFailed: true });
      });
  },

  onToggleCredit() {
    this.setData({ creditOpen: !this.data.creditOpen });
  },

  loadProfile() {
    return request({ url: "/api/user/profile" })
      .then((body) => {
        const p = body || {};
        const site = this.data.site || config.SITE;
        this.setData({
          profile: { nickname: p.nickname || "", phone: p.phone || "" },
          displayName: p.nickname || "微信用户",
          avatarText: p.nickname ? Array.from(p.nickname)[0] : (Array.from(site.name || "仓")[0] || "仓"),
          phoneText: p.phone ? formatPhoneDisplay(p.phone) : "",
        });
      })
      .catch(() => {});
  },

  onEditProfile() {
    this.setData({
      editingProfile: true,
      profileMsg: "",
      profileForm: { nickname: this.data.profile.nickname || "", phone: this.data.profile.phone || "" },
    });
  },

  onCancelProfile() {
    if (this.data.savingProfile) return;
    this.setData({ editingProfile: false, profileMsg: "" });
  },

  onProfileInput(e) {
    const field = e.currentTarget.dataset.field;
    const val = field === "phone" ? String(e.detail.value || "").replace(/\D/g, "").slice(0, 11) : e.detail.value;
    this.setData({ [`profileForm.${field}`]: val });
  },

  onSaveProfile() {
    if (this.data.savingProfile) return Promise.resolve();
    const nickname = (this.data.profileForm.nickname || "").trim();
    const phone = (this.data.profileForm.phone || "").trim();
    if (phone && !/^1\d{10}$/.test(phone)) {
      this.setData({ profileMsg: "手机号格式不对，请填写 11 位手机号或留空" });
      return Promise.resolve();
    }
    this.setData({ savingProfile: true, profileMsg: "" });
    return request({
      url: "/api/user/profile",
      method: "PUT",
      data: { nickname: nickname || null, phone: phone || null },
    })
      .then((body) => {
        const p = (body && body.nickname !== undefined) ? body : { nickname, phone };
        const site = this.data.site || config.SITE;
        this.setData({
          savingProfile: false,
          editingProfile: false,
          profile: { nickname: p.nickname || "", phone: p.phone || "" },
          displayName: p.nickname || "微信用户",
          avatarText: p.nickname ? Array.from(p.nickname)[0] : (Array.from(site.name || "仓")[0] || "仓"),
          phoneText: p.phone ? formatPhoneDisplay(p.phone) : "",
        });
        if (typeof wx.showToast === "function") wx.showToast({ title: "资料已保存", icon: "none" });
      })
      .catch((err) => {
        const detail = err && err.data && err.data.detail;
        this.setData({ savingProfile: false, profileMsg: typeof detail === "string" ? detail : "保存失败，请稍后重试" });
      });
  },

  // 地址与结算记录独立加载：互不拖累；序号闸拒绝旧响应覆盖新列表
  async loadAddresses() {
    const seq = (this._addrSeq = (this._addrSeq || 0) + 1);
    try {
      const body = await request({ url: "/api/addresses" });
      if (seq !== this._addrSeq) return;
      const list = body.items || [];
      this.setData({
        addresses: list,
        addressViews: list.map((a) => ({
          id: a.id,
          tag: a.tag,
          text: a.text,
          contactLine: contactLineOf(a),
        })),
        loadFailed: false,
      });
    } catch (err) {
      if (seq !== this._addrSeq) return;
      this.setData({ loadFailed: true });
    }
  },

  async loadRecords() {
    const seq = (this._recSeq = (this._recSeq || 0) + 1);
    try {
      const body = await request({ url: "/api/orders/mine" });
      if (seq !== this._recSeq) return;
      this.setData({ records: buildSettleRecords(body.items), recFailed: false });
    } catch (err) {
      if (seq !== this._recSeq) return;
      this.setData({ recFailed: true });
    }
  },

  onAddOpen() {
    this.setData({
      adding: true,
      editingId: null,
      msg: "",
      formMsgOk: false,
      form: { tag: "", text: "", contact_name: "", phone: "" },
    });
  },

  onEditAddress(e) {
    const id = e.currentTarget.dataset.id;
    const a = (this.data.addresses || []).find((x) => String(x.id) === String(id));
    if (!a) return;
    const f = addressFieldsFromBook(a);
    this.setData({
      adding: true,
      editingId: a.id,
      msg: "",
      formMsgOk: false,
      form: { tag: a.tag || "", text: a.text || "", contact_name: f.contact_name, phone: f.phone },
    });
  },

  onAddCancel() {
    if (this.data.saving) return; // 保存中不可取消
    this.setData({ adding: false, editingId: null });
  },

  onFormInput(e) {
    const field = e.currentTarget.dataset.field;
    const val = field === "phone" ? String(e.detail.value || "").replace(/\D/g, "").slice(0, 11) : e.detail.value;
    this.setData({ [`form.${field}`]: val });
  },

  async onAddSave() {
    if (this.data.saving) return;
    const { tag, text, contact_name, phone } = this.data.form;
    if (!tag.trim() || !text.trim()) {
      this.setData({ msg: "请填写称呼和详细地址", formMsgOk: false });
      return;
    }
    if (phone.trim() && !/^1\d{10}$/.test(phone.trim())) {
      this.setData({ msg: "手机号请填写 11 位数字", formMsgOk: false });
      return;
    }
    if (!contact_name.trim() && !phone.trim()) {
      this.setData({ msg: "联系人与手机号至少填一项", formMsgOk: false });
      return;
    }
    const name = contact_name.trim();
    const ph = phone.trim();
    const data = {
      tag: tag.trim(),
      text: text.trim(),
      contact_name: name || null,
      phone: ph || null,
      contact: `${name} ${ph}`.trim().slice(0, 40),
    };
    this.setData({ saving: true, msg: "", formMsgOk: false });
    const editingId = this.data.editingId;
    try {
      await request({
        url: editingId != null ? `/api/addresses/${editingId}` : "/api/addresses",
        method: editingId != null ? "PUT" : "POST",
        data,
      });
      this.setData({ adding: false, editingId: null, msg: "已保存", formMsgOk: true });
      await this.loadAddresses();
    } catch (err) {
      const detail = err && err.data && err.data.detail;
      this.setData({ msg: typeof detail === "string" ? detail : "保存失败，请重试", formMsgOk: false });
    } finally {
      this.setData({ saving: false });
    }
  },

  onDeleteAddress(e) {
    const id = e.currentTarget.dataset.id;
    wx.showModal({
      title: "删除该地址？",
      content: "删除后下单时不能再选它",
      confirmText: "删除",
      confirmColor: "#A8372B",
      success: async (res) => {
        if (!res.confirm) return;
        try {
          await request({ url: `/api/addresses/${id}`, method: "DELETE" });
          await this.loadAddresses();
        } catch (err) {
          this.setData({ msg: "删除失败，请重试", formMsgOk: false });
        }
      },
    });
  },

  onCallSite() {
    callSitePhone(this.data.site && this.data.site.phone);
  },

  onNavSite() {
    const r = navigateToSite(this.data.site);
    if (r === "copied") this.setData({ hint: "地址已复制，粘贴到地图即可导航" });
  },

  onCopyAddr() {
    if (typeof wx.setClipboardData !== "function") return;
    wx.setClipboardData({ data: (this.data.site && this.data.site.addr) || "" });
  },

  onLogout() {
    wx.showModal({
      title: "退出登录？",
      content: "退出后需重新登录才能查看订单与地址",
      confirmColor: "#2F5D3A",
      success: (res) => {
        if (!res.confirm) return;
        clearLogin();
        if (typeof getApp === "function") {
          const app = getApp();
          if (app && app.globalData) app.globalData.session = "";
        }
        wx.reLaunch({ url: "/pages/login/login" });
      },
    });
  },
});
