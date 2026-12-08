const { request } = require("../../utils/request.js");

Page({
  data: {
    messages: [], // {from: 'user'|'agent', text, card?}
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
      this.setData({
        typing: false,
        messages: this.data.messages.concat([{ from: "agent", text: "没问成，请稍后再试" }]),
      });
      this._scrollBottom();
      return;
    }
    this.setData({
      typing: false,
      messages: this.data.messages.concat([{ from: "agent", text: reply.reply, card: reply.card || null }]),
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
});
