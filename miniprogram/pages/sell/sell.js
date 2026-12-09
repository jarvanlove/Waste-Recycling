const { request } = require("../../utils/request.js");
const { groupPrices } = require("../../utils/group-prices.js");
const { togglePick, setQty, buildItems, estimatedTotal, topMovers, lineAmountText, validateForSubmit, resolveSubmitAddress, reconcileAddrSel, applyPrefill, MANUAL_ADDRESS } = require("../../utils/order-form.js");
const { loadSite } = require("../../utils/site.js");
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
    addresses: [],
    addrSel: null, // 选中地址 id；null=未初始化，MANUAL_ADDRESS = 其他地址（手输）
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
    // 问一问草稿预填：storage 交接，价目加载完成后消费（防价目未到丢预填）。
    // 0.12.0 起按 category_id 消费（名字仅展示）；sell_prefill 是一次性钥匙——
    // 存在即清除（含旧版仅名字的脏数据），防代码回滚后旧格式复活误消费
    const prefill = wx.getStorageSync("sell_prefill");
    if (prefill) {
      wx.removeStorageSync("sell_prefill");
      if (prefill.category_id != null) this._prefill = prefill;
    }
  },
  onShow() {
    this.loadPrices();
    this.loadAddresses();
    loadSite(getApp().globalData).then((site) => this.setData({ site }));
  },
  loadAddresses() {
    // 地址簿拉取失败不阻塞下单：静默落回手输。
    // 选择按地址 id 调和：手输内容/显式手输粘住，已选地址消失转手输重选（不静默改投）。
    request({ url: "/api/addresses" })
      .then((body) => {
        const items = body.items || [];
        this.setData({
          addresses: items,
          addrSel: reconcileAddrSel(items, this.data.addrSel, this.data.address),
        });
      })
      .catch(() => {});
  },
  loadPrices() {
    const seq = (this._reqSeq = (this._reqSeq || 0) + 1);
    this.setData({ loading: true, loadFailed: false });
    request({ url: "/api/prices/today" })
      .then((data) => {
        if (seq !== this._reqSeq) return;
        const items = data.items || [];
        this._allGroups = groupPrices(items);
        // 0.12.0 起 priceMap 以 category_id 为键（值带 category_name 供报错/预填文案反查）：
        // 同名品类（夹具层）互不串行，勾选态/明细/预填全程 id 主键
        this._priceMap = {};
        for (const item of items) {
          this._priceMap[item.category_id] = {
            category_id: item.category_id,
            category_name: item.category_name,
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
        // 消费问一问预填（价目已就位，品类 id 不在价目则静默丢弃——价目已换语义）
        if (this._prefill) {
          const before = Object.keys(this._picked || {}).length;
          this._picked = applyPrefill(this._picked || {}, this._prefill, this._priceMap);
          const applied = Object.keys(this._picked).length > before;
          const prefillName = (this._priceMap[this._prefill.category_id] || {}).category_name;
          this._prefill = null;
          if (applied && prefillName) {
            this.setData({ msg: `已按「问一问」草稿预填：${prefillName}` });
          }
          this._refresh();
        }
      })
      .catch(() => {
        if (seq !== this._reqSeq) return;
        this._allGroups = [];
        this._priceMap = {};
        this.setData({ groups: [], loading: false, loadFailed: true });
      });
  },
  // picked(id→qty) → 视图模型：勾选态、估重输入、小计、预估总额
  _refresh() {
    const picked = this._picked || {};
    const groups = (this._allGroups || []).map((g) => ({
      parent_name: g.parent_name,
      items: g.items.map((it) => {
        const qty = picked[it.category_id];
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
    this._picked = togglePick(this._picked || {}, e.currentTarget.dataset.id);
    this.setData({ msg: "" });
    this._refresh();
  },
  onQtyInput(e) {
    this._picked = setQty(this._picked || {}, e.currentTarget.dataset.id, e.detail.value);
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
  onAddrSelect(e) {
    this.setData({ addrSel: e.currentTarget.dataset.sel });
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
    let homeAddress = null;
    if (this.data.mode === "home") {
      const resolved = resolveSubmitAddress(this.data.addresses, this.data.addrSel, this.data.address);
      if (resolved.error) {
        this.setData({ msg: resolved.error });
        return;
      }
      homeAddress = resolved.address;
    }
    this.setData({ submitting: true, msg: "" });
    request({
      url: "/api/orders",
      method: "POST",
      data: {
        type: this.data.mode === "home" ? "pickup" : "dropoff",
        time_slot: this.data.mode === "home" ? this.data.slot : null,
        address: homeAddress,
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
