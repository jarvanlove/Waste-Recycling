const { request } = require("../../utils/request.js");
const { groupPrices } = require("../../utils/group-prices.js");
const { togglePick, setQty, buildItems, estimatedTotal, topMovers, lineAmountText, validateForSubmit } = require("../../utils/order-form.js");
const config = require("../../config.js");

Page({
  data: {
    groups: [],
    movers: [],
    dateText: "",
    badgeText: "",
    mode: "home", // home=上门收 | station=送到站
    slots: config.SLOTS.map((s) => ({ label: s, day: s.slice(0, 4), time: s.slice(5) })),
    slot: config.SLOTS[1],
    address: "",
    site: config.SITE,
    hint: "",
    total: "0.00",
    canSubmit: false,
    submitting: false,
    msg: "",
    loading: true,
    loadFailed: false,
  },
  onLoad(options) {
    // 首页「上门收 / 送到站」入口预选回收方式
    if (options && options.mode === "station") this.setData({ mode: "station" });
    if (options && options.mode === "door") this.setData({ mode: "home" });
  },
  onShow() {
    this.loadPrices();
  },
  loadPrices() {
    const seq = (this._reqSeq = (this._reqSeq || 0) + 1);
    this.setData({ loading: true, loadFailed: false });
    request({ url: "/api/prices/today" })
      .then((data) => {
        if (seq !== this._reqSeq) return;
        const items = data.items || [];
        this._allGroups = groupPrices(items);
        this._priceMap = {};
        for (const item of items) {
          this._priceMap[item.category_name] = {
            category_id: item.category_id,
            price: item.unit_price,
            unit: item.unit,
            pricing_type: item.pricing_type,
          };
        }
        const eff = data.effective_date ? new Date(`${data.effective_date}T00:00:00`) : null;
        this.setData({
          movers: topMovers(items),
          dateText: eff ? `${eff.getMonth() + 1}月${eff.getDate()}日` : "",
          badgeText: data.effective_date && data.effective_date === data.date ? "今日已更新" : "沿用昨日价目",
          loading: false,
          loadFailed: false,
        });
        this._refresh();
      })
      .catch(() => {
        if (seq !== this._reqSeq) return;
        this._allGroups = [];
        this._priceMap = {};
        this.setData({ groups: [], loading: false, loadFailed: true });
      });
  },
  // picked(name→qty) → 视图模型：勾选态、估重输入、小计、预估总额
  _refresh() {
    const picked = this._picked || {};
    const groups = (this._allGroups || []).map((g) => ({
      parent_name: g.parent_name,
      items: g.items.map((it) => {
        const qty = picked[it.category_name];
        const on = qty !== undefined;
        const n = parseFloat(qty);
        return Object.assign({}, it, {
          on,
          qty: on ? qty : "",
          qtyLabel: it.pricing_type === "unit" ? "数量" : "估重",
          sub: on && Number.isFinite(n) && n > 0 ? `约 ¥${lineAmountText(it.unit_price, n)}` : "",
        });
      }),
    }));
    this.setData({
      groups,
      total: estimatedTotal(picked, this._priceMap || {}),
      canSubmit: buildItems(picked, this._priceMap || {}).length > 0 && !this.data.submitting,
    });
  },
  onToggle(e) {
    this._picked = togglePick(this._picked || {}, e.currentTarget.dataset.name);
    this.setData({ msg: "" });
    this._refresh();
  },
  onQtyInput(e) {
    this._picked = setQty(this._picked || {}, e.currentTarget.dataset.name, e.detail.value);
    this._refresh();
  },
  onMode(e) {
    this.setData({ mode: e.currentTarget.dataset.mode });
  },
  onSlot(e) {
    this.setData({ slot: e.currentTarget.dataset.slot });
  },
  onAddressInput(e) {
    this.setData({ address: e.detail.value });
  },
  onCopyAddr() {
    wx.setClipboardData({
      data: `${this.data.site.name} ${this.data.site.addr}`,
      success: () => this.setData({ hint: "地址已复制，粘贴到地图即可导航" }),
    });
  },
  onSubmit() {
    if (this.data.submitting) return;
    const picked = this._picked || {};
    const items = buildItems(picked, this._priceMap || {});
    if (items.length === 0) {
      this.setData({ msg: "先勾选品类，并填写估重 / 数量" });
      return;
    }
    const invalid = validateForSubmit(picked, this._priceMap || {});
    if (invalid) {
      this.setData({ msg: invalid });
      return;
    }
    if (this.data.mode === "home" && !this.data.address.trim()) {
      this.setData({ msg: "请填写上门地址（含联系人与电话）" });
      return;
    }
    this.setData({ submitting: true, msg: "" });
    request({
      url: "/api/orders",
      method: "POST",
      data: {
        type: this.data.mode === "home" ? "pickup" : "dropoff",
        time_slot: this.data.mode === "home" ? this.data.slot : null,
        address: this.data.mode === "home" ? this.data.address.trim() : null,
        items,
      },
    })
      .then(() => {
        this._picked = {};
        this._refresh();
        this.setData({ submitting: false });
        wx.switchTab({ url: "/pages/orders/orders" });
      })
      .catch((err) => {
        const detail = err && err.data && err.data.detail;
        this.setData({
          submitting: false,
          msg: typeof detail === "string" ? detail : "提交失败，请稍后重试",
        });
      });
  },
});
