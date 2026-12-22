const { request } = require("../../utils/request.js");
const { buildSettleRecords } = require("../../utils/mine-view.js");
const { loadSite } = require("../../utils/site.js");
const config = require("../../config.js");

Page({
  data: {
    site: config.SITE, // onShow 经 loadSite 替换为服务端单例（失败保持本地兜底）
    avatarText: Array.from(config.SITE.name)[0],
    addresses: [],
    records: [],
    loadFailed: false,
    recFailed: false,
    adding: false,
    saving: false,
    msg: "",
    form: { tag: "", text: "", contact: "" },
  },

  onShow() {
    loadSite(getApp().globalData).then((site) => this.setData({ site, avatarText: Array.from(site.name)[0] || "仓" }));
    this.loadAddresses();
    this.loadRecords();
  },

  // 地址与结算记录独立加载：互不拖累；序号闸拒绝旧响应覆盖新列表
  async loadAddresses() {
    const seq = (this._addrSeq = (this._addrSeq || 0) + 1);
    try {
      const body = await request({ url: "/api/addresses" });
      if (seq !== this._addrSeq) return;
      this.setData({ addresses: body.items, loadFailed: false });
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
    this.setData({ adding: true, msg: "", form: { tag: "", text: "", contact: "" } });
  },

  onAddCancel() {
    if (this.data.saving) return; // 保存中不可取消：旧响应不得关掉新草稿
    this.setData({ adding: false });
  },

  onFormInput(e) {
    const field = e.currentTarget.dataset.field;
    this.setData({ [`form.${field}`]: e.detail.value });
  },

  async onAddSave() {
    if (this.data.saving) return;
    const { tag, text, contact } = this.data.form;
    if (!tag.trim() || !text.trim() || !contact.trim()) {
      this.setData({ msg: "请填写称呼、地址和联系方式" });
      return;
    }
    this.setData({ saving: true, msg: "" });
    try {
      await request({
        url: "/api/addresses",
        method: "POST",
        data: { tag: tag.trim(), text: text.trim(), contact: contact.trim() },
      });
      this.setData({ adding: false, msg: "已保存" });
      await this.loadAddresses();
    } catch (err) {
      const detail = err && err.data && err.data.detail;
      this.setData({ msg: typeof detail === "string" ? detail : "保存失败，请重试" });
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
      success: async (res) => {
        if (!res.confirm) return;
        try {
          await request({ url: `/api/addresses/${id}`, method: "DELETE" });
          await this.loadAddresses();
        } catch (err) {
          this.setData({ msg: "删除失败，请重试" });
        }
      },
    });
  },
});
