const { request } = require("../../utils/request.js");
const { ICONS } = require("../../utils/icons.js");

Page({
  data: {
    icons: ICONS,
    chips: ["旧空调报价", "今日纸价", "查我的订单"],
    messages: [], // {from: 'user'|'agent', text, card?, order_card?, out_of_domain?}
    usedCards: {}, // 消息 index → 已点
    input: "",
    typing: false,
    dateText: "",
    scrollInto: "",
  },

  onLoad() {
    request({ url: "/api/prices/today" })
      .then((body) => {
        const eff = body.effective_date ? new Date(`${body.effective_date}T00:00:00`) : null;
        if (eff && !Number.isNaN(eff.getTime())) {
          this.setData({ dateText: `${eff.getMonth() + 1}月${eff.getDate()}日` });
        }
      })
      .catch(() => {});
  },

  onInput(e) {
    this.setData({ input: e.detail.value });
  },

  onChipTap(e) {
    const q = e.currentTarget.dataset.q;
    if (!q) return;
    this.setData({ input: q });
    return this.onSend();
  },

  _scrollBottom() {
    this.setData({ scrollInto: `end-${this.data.messages.length}` });
  },

  async onSend() {
    const text = (this.data.input || "").trim();
    if (!text || this.data.typing) return; // 打字中禁止重复发送
    this.setData({
      input: "",
      typing: true,
      messages: this.data.messages.concat([{ from: "user", text }]),
    });
    this._scrollBottom();
    let reply;
    try {
      reply = await request({ url: "/api/agent/chat", method: "POST", data: { message: text } });
    } catch (err) {
      const msg = (err && err.message && err.message.indexOf("Mock") !== -1) ? err.message : "没问成，请稍后再试";
      this.setData({
        typing: false,
        messages: this.data.messages.concat([{ from: "agent", text: msg }]),
      });
      this._scrollBottom();
      return;
    }
    this.setData({
      typing: false,
      messages: this.data.messages.concat([{
        from: "agent",
        text: reply.reply,
        card: reply.card || null,
        order_card: reply.order_card || null,
        out_of_domain: reply.out_of_domain === true,
      }]),
    });
    this._scrollBottom();
  },

  onCardTap(e) {
    const idx = e.currentTarget.dataset.idx;
    const msg = this.data.messages[idx];
    if (!msg || !msg.card || this.data.usedCards[idx]) return;
    wx.setStorageSync("sell_prefill", {
      category_id: msg.card.category_id,
      category_name: msg.card.category_name,
      quantity: msg.card.quantity,
    });
    this.setData({
      [`usedCards.${idx}`]: true,
      [`messages.${idx}.cardAction`]: "已填进下单页",
    });
    wx.navigateTo({ url: "/pages/sell/sell" });
  },

  onOrderCardTap(e) {
    const id = e.currentTarget.dataset.id;
    if (id != null && id !== "") {
      wx.navigateTo({ url: `/pages/order-detail/order-detail?id=${id}` });
    } else {
      wx.switchTab({ url: "/pages/orders/orders" });
    }
  },

  goSellDoor() {
    wx.navigateTo({ url: "/pages/sell/sell?mode=door" });
  },
  goSellStation() {
    wx.navigateTo({ url: "/pages/sell/sell?mode=station" });
  },
});
