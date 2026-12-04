const { request } = require("../../utils/request.js");
const { buildSettleRecords } = require("../../utils/mine-view.js");
const config = require("../../config.js");

Page({
  data: {
    site: config.SITE,
    addresses: [],
    records: [],
    loadFailed: false,
    adding: false,
    saving: false,
    msg: "",
    form: { tag: "", text: "", contact: "" },
  },

  onShow() {
    this.load();
  },

  async load() {
    try {
      const [addrBody, ordersBody] = await Promise.all([
        request({ url: "/api/addresses" }),
        request({ url: "/api/orders/mine" }),
      ]);
      this.setData({
        addresses: addrBody.items,
        records: buildSettleRecords(ordersBody.items),
        loadFailed: false,
      });
    } catch (err) {
      this.setData({ loadFailed: true });
    }
  },

  onAddOpen() {
    this.setData({ adding: true, msg: "", form: { tag: "", text: "", contact: "" } });
  },

  onAddCancel() {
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
      await this.load();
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
          await this.load();
        } catch (err) {
          this.setData({ msg: "删除失败，请重试" });
        }
      },
    });
  },
});
