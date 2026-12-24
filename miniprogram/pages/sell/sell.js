const { request } = require("../../utils/request.js");
const { groupPrices } = require("../../utils/group-prices.js");
const {
  togglePick, setQty, buildItems, buildRefCards, estimatedTotal, topMovers, lineAmountText,
  validateForSubmit, applyPrefill, MANUAL_ADDRESS,
  stepQty, buildDateOptions, buildSlotsForDate, defaultBookingSelection,
  parsePastedAddress, addressFieldsFromBook, validateBookingForm,
} = require("../../utils/order-form.js");
const { loadSite } = require("../../utils/site.js");
const { callSitePhone, navigateToSite } = require("../../utils/site-actions.js");
const { ICONS } = require("../../utils/icons.js");
const config = require("../../config.js");

Page({
  data: {
    icons: ICONS,
    manualValue: MANUAL_ADDRESS,
    step: 1, // 1=选品卖废品 | 2=确认预约
    mode: "home", // home=上门收 | station=送到站
    allGroups: [],
    groups: [],
    rows: [],
    tabs: ["全部"],
    activeTab: "全部",
    movers: [],
    pickedList: [],
    pickedCount: 0,
    total: "0.00",
    totalDisplay: "¥0.00",
    estimatePending: false,
    refCards: [],
    canSubmit: false,
    submitting: false,
    msg: "",
    loading: true,
    loadFailed: false,
    dateOptions: [],
    dateIndex: 0,
    slotDate: "",
    slotOptions: [],
    timeSlot: "",
    address: "",
    contact_name: "",
    contact_phone: "",
    remark: "",
    addresses: [],
    addrSel: MANUAL_ADDRESS,
    addressTag: "",
    addrListOpen: false,
    errorTitle: "",
    errorMsg: "",
    errorSummary: "",
    errorField: "",
    site: config.SITE,
    hint: "",
  },

  onLoad(options) {
    const optMode = options && options.mode;
    if (optMode === "station") this.setData({ mode: "station" });
    if (optMode === "door") this.setData({ mode: "home" });
    this._setNavTitle(optMode === "station" ? "送到站" : optMode === "door" ? "上门收" : "卖废品");
    const now = new Date();
    const def = defaultBookingSelection(now);
    const dateOptions = buildDateOptions(now);
    this.setData({
      dateOptions,
      dateIndex: def.dateIndex,
      slotDate: def.slotDate,
      slotOptions: buildSlotsForDate(def.slotDate, now),
      timeSlot: def.timeSlot,
    });
    // 问一问草稿预填：一次性 storage 交接，价目到达后按 category_id 消费
    const prefill = wx.getStorageSync("sell_prefill");
    if (prefill) {
      wx.removeStorageSync("sell_prefill");
      if (prefill.category_id != null) this._prefill = prefill;
    }
  },

  onShow() {
    this.loadPrices();
    this.loadAddresses();
    if (typeof getApp === "function") {
      const app = getApp();
      if (app && app.globalData) loadSite(app.globalData).then((site) => this.setData({ site }));
    }
    this.loadProfileDefaults();
    this._refreshSlotsNow();
  },

  _setNavTitle(title) {
    if (typeof wx.setNavigationBarTitle === "function") {
      wx.setNavigationBarTitle({ title });
    }
  },

  _scrollTop() {
    if (typeof wx.pageScrollTo === "function") wx.pageScrollTo({ scrollTop: 0, duration: 0 });
  },

  _toast(text) {
    if (typeof wx.showToast === "function") wx.showToast({ title: text, icon: "none" });
  },

  _refreshSlotsNow() {
    const now = new Date();
    const dateOptions = buildDateOptions(now);
    let dateIndex = this.data.dateIndex;
    if (!dateOptions[dateIndex]) dateIndex = 0;
    const slotDate = dateOptions[dateIndex].date;
    const slotOptions = buildSlotsForDate(slotDate, now);
    let timeSlot = this.data.timeSlot;
    const cur = slotOptions.find((s) => s.label === timeSlot);
    if (!cur || !cur.available) {
      const first = slotOptions.find((s) => s.available);
      timeSlot = first ? first.label : "";
    }
    this.setData({ dateOptions, dateIndex, slotDate, slotOptions, timeSlot });
  },

  loadProfileDefaults() {
    request({ url: "/api/user/profile" })
      .then((body) => {
        if (!body) return;
        const patch = {};
        if (!this._phoneTouched && !this.data.contact_phone && body.phone) patch.contact_phone = body.phone;
        if (!this._nameTouched && !this.data.contact_name && body.nickname) patch.contact_name = body.nickname;
        if (Object.keys(patch).length) this.setData(patch);
      })
      .catch(() => {});
  },

  loadAddresses() {
    request({ url: "/api/addresses" })
      .then((body) => {
        const items = body.items || [];
        let addrSel = this.data.addrSel;
        let patch = { addresses: items };
        if (addrSel == null || (addrSel === MANUAL_ADDRESS && !this.data.address) || (addrSel !== MANUAL_ADDRESS && !items.some((a) => String(a.id) === String(addrSel)))) {
          addrSel = items.length ? items[0].id : MANUAL_ADDRESS;
          patch.addrSel = addrSel;
          patch.addressTag = "";
          if (addrSel !== MANUAL_ADDRESS && !this.data.address) {
            const fields = addressFieldsFromBook(items.find((a) => a.id === addrSel));
            patch.address = fields.text;
            if (!this._nameTouched && fields.contact_name) patch.contact_name = fields.contact_name;
            if (!this._phoneTouched && fields.phone) patch.contact_phone = fields.phone;
            patch.addressTag = (items.find((a) => a.id === addrSel) || {}).tag || "";
          }
        }
        this.setData(patch);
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
        const tabs = ["全部"].concat(this._allGroups.map((g) => g.parent_name));
        const activeTab = tabs.indexOf(this.data.activeTab) >= 0 ? this.data.activeTab : "全部";
        this.setData({ movers: topMovers(items), tabs, activeTab, loading: false, loadFailed: false });
        this._refresh();
        if (this._prefill) {
          const before = Object.keys(this._picked || {}).length;
          this._picked = applyPrefill(this._picked || {}, this._prefill, this._priceMap);
          const applied = Object.keys(this._picked).length > before;
          const prefillName = (this._priceMap[this._prefill.category_id] || {}).category_name;
          this._prefill = null;
          if (applied && prefillName) this.setData({ msg: `已按「问一问」草稿预填：${prefillName}` });
          this._refresh();
        }
      })
      .catch(() => {
        if (seq !== this._reqSeq) return;
        this._allGroups = [];
        this._priceMap = {};
        this.setData({ groups: [], rows: [], loading: false, loadFailed: true });
      });
  },

  _refresh() {
    const picked = this._picked || {};
    const priceMap = this._priceMap || {};
    const allGroups = (this._allGroups || []).map((g) => ({
      parent_name: g.parent_name,
      items: g.items.map((it) => {
        const qty = picked[it.category_id];
        const on = qty !== undefined;
        const n = parseFloat(qty);
        return Object.assign({}, it, {
          on,
          isUnit: it.pricing_type === "unit",
          qty: on ? qty : "",
          sub: on && Number.isFinite(n) && n > 0 ? `约 ¥${lineAmountText(it.unit_price, n)}` : "",
        });
      }),
    }));
    const groups = this.data.activeTab === "全部"
      ? allGroups
      : allGroups.filter((g) => g.parent_name === this.data.activeTab);
    const rows = [];
    const showGroupTitle = this.data.activeTab === "全部" && groups.length > 1;
    groups.forEach((g) => {
      if (showGroupTitle) {
        rows.push({ key: "g-" + g.parent_name, isGroup: true, groupTitle: g.parent_name });
      }
      g.items.forEach((it) => rows.push(Object.assign({ key: "c-" + it.category_id, isGroup: false }, it)));
    });
    const checkedIds = Object.keys(picked).filter((id) => !!priceMap[id]);
    const pickedList = [];
    checkedIds.forEach((id) => {
      const meta = priceMap[id];
      const n = parseFloat(picked[id]);
      const unit = meta.unit || (meta.pricing_type === "unit" ? "台" : "kg");
      const valid = Number.isFinite(n) && n > 0;
      pickedList.push({
        id: meta.category_id,
        name: meta.category_name,
        label: valid ? `${meta.category_name} ${picked[id]}${unit}` : `${meta.category_name} 待填`,
      });
    });
    const total = estimatedTotal(picked, priceMap);
    const estimatePending = !!this.data.estimatePending;
    this.setData({
      allGroups,
      groups,
      rows,
      refCards: buildRefCards(priceMap, picked),
      pickedList,
      pickedCount: checkedIds.length,
      total,
      totalDisplay: estimatePending ? (total === "0.00" ? "按实称为准" : `约 ¥${total}`) : `¥${total}`,
      canSubmit: checkedIds.length > 0 && !this.data.submitting,
    });
  },

  onTab(e) {
    this.setData({ activeTab: e.currentTarget.dataset.tab || "全部" });
    this._refresh();
  },

  onToggle(e) {
    this._picked = togglePick(this._picked || {}, e.currentTarget.dataset.id);
    this.setData({ msg: "" });
    this._refresh();
  },

  onStepQty(e) {
    const ds = e.currentTarget.dataset;
    const id = ds.id;
    const meta = (this._priceMap || {})[id];
    const isUnit = meta && meta.pricing_type === "unit";
    this._picked = stepQty(this._picked || {}, id, Number(ds.dir) || 1, isUnit);
    this._refresh();
  },

  onQtyInput(e) {
    this._picked = setQty(this._picked || {}, e.currentTarget.dataset.id, e.detail.value);
    this._refresh();
  },

  onRefTap(e) {
    const id = e.currentTarget.dataset.id;
    const qty = String(e.currentTarget.dataset.qty || "");
    if (!id || !qty) return;
    this._picked = setQty(this._picked || {}, id, qty);
    this.setData({ activeTab: "全部", msg: "" });
    this._refresh();
  },

  onToggleEstimatePending() {
    this.setData({
      estimatePending: !this.data.estimatePending,
      errorMsg: "",
      errorTitle: "",
      errorSummary: "",
      errorField: "",
    });
    this._refresh();
  },

  onRemoveChip(e) {
    const id = e.currentTarget.dataset.id;
    const next = Object.assign({}, this._picked);
    delete next[id];
    this._picked = next;
    this._refresh();
  },

  _step1Title() {
    return this.data.mode === "station" ? "送到站" : this.data.mode === "home" ? "上门收" : "卖废品";
  },

  _step2Title() {
    return this.data.mode === "station" ? "确认送到站" : "确认上门预约";
  },

  onMode(e) {
    const nextMode = e.currentTarget.dataset.mode;
    if (nextMode !== "home" && nextMode !== "station") return;
    this.setData({ mode: nextMode, errorMsg: "", errorTitle: "", errorSummary: "", errorField: "", hint: "" });
    this._setNavTitle(this.data.step === 2 ? this._step2Title() : this._step1Title());
  },

  onBackStep() {
    this.setData({ step: 1, errorMsg: "", errorTitle: "", errorSummary: "", errorField: "" });
    this._setNavTitle(this._step1Title());
    this._scrollTop();
  },

  onNext() {
    const picked = this._picked || {};
    const priceMap = this._priceMap || {};
    const checkedCount = Object.keys(picked).filter((id) => priceMap[id]).length;
    if (checkedCount === 0) {
      this._showError("还差一项信息就能提交", "请先勾选要卖的品类", "", "请先勾选品类");
      return;
    }
    const invalid = validateForSubmit(picked, priceMap, this.data.estimatePending);
    if (invalid) {
      this._showError("还差一项信息就能提交", invalid, "", invalid);
      return;
    }
    this._refreshSlotsNow();
    this.setData({ step: 2, msg: "", errorMsg: "", errorTitle: "", errorSummary: "", errorField: "" });
    this._setNavTitle(this._step2Title());
    this._scrollTop();
  },

  onToggleAddrList() {
    this.setData({ addrListOpen: !this.data.addrListOpen });
  },

  onAddrSelect(e) {
    const sel = e.currentTarget.dataset.sel;
    if (sel === MANUAL_ADDRESS || sel === "manual") {
      this.setData({ addrSel: MANUAL_ADDRESS, addressTag: "", addrListOpen: false });
      return;
    }
    const found = (this.data.addresses || []).find((a) => String(a.id) === String(sel));
    if (!found) return;
    const fields = addressFieldsFromBook(found);
    this._phoneTouched = true;
    this._nameTouched = true;
    this.setData({
      addrSel: found.id,
      addressTag: found.tag || "",
      address: fields.text,
      contact_name: fields.contact_name,
      contact_phone: fields.phone,
      addrListOpen: false,
      errorField: "",
      errorMsg: "",
      errorTitle: "",
      errorSummary: "",
    });
  },

  onPasteAddress() {
    if (typeof wx.getClipboardData !== "function") {
      this._toast("当前环境不支持读取剪贴板，请手动输入");
      return;
    }
    wx.getClipboardData({
      success: (res) => {
        const raw = (res && res.data) || "";
        if (!String(raw).trim()) {
          this._toast("剪贴板是空的，先去微信复制整段地址");
          return;
        }
        const parsed = parsePastedAddress(raw);
        const patch = { addrSel: MANUAL_ADDRESS, addressTag: "", addrListOpen: false, hint: "" };
        if (parsed.text) {
          patch.address = parsed.text;
          this._clearFieldErrorIf("address");
        }
        if (parsed.contact_name) patch.contact_name = parsed.contact_name;
        if (parsed.phone) {
          patch.contact_phone = parsed.phone;
          this._phoneTouched = true;
        }
        if (this.data.errorField === "contact_phone" && parsed.phone) this._clearFieldErrorIf("contact_phone");
        this.setData(patch);
        this._toast(parsed.phone ? "已识别地址与手机号，请核对" : "已粘贴地址文本，请补全手机号");
      },
      fail: () => this._toast("读取剪贴板失败，请手动粘贴或输入"),
    });
  },

  _clearFieldErrorIf(field) {
    if (this.data.errorField === field) {
      this.setData({ errorField: "", errorMsg: "", errorTitle: "", errorSummary: "" });
    }
  },

  onAddressInput(e) {
    this._clearFieldErrorIf("address");
    this.setData({ address: e.detail.value, addrSel: MANUAL_ADDRESS });
  },
  onContactNameInput(e) {
    this._nameTouched = true;
    this.setData({ contact_name: e.detail.value });
  },
  onPhoneInput(e) {
    this._phoneTouched = true;
    this._clearFieldErrorIf("contact_phone");
    const digits = String(e.detail.value || "").replace(/\D/g, "").slice(0, 11);
    this.setData({ contact_phone: digits });
  },
  onRemarkInput(e) {
    this._clearFieldErrorIf("remark");
    this.setData({ remark: e.detail.value });
  },

  onDateSelect(e) {
    const idx = Number(e.currentTarget.dataset.index);
    const d = this.data.dateOptions[idx];
    if (!d) return;
    const slotOptions = buildSlotsForDate(d.date, new Date());
    const first = slotOptions.find((s) => s.available);
    this.setData({ dateIndex: idx, slotDate: d.date, slotOptions, timeSlot: first ? first.label : "" });
    this._clearFieldErrorIf("time_slot");
  },

  onSlotSelect(e) {
    const label = e.currentTarget.dataset.label;
    const slot = (this.data.slotOptions || []).find((s) => s.label === label);
    if (!slot) return;
    if (!slot.available) {
      this._toast("该时段已过，请选择其他时间");
      return;
    }
    this.setData({ timeSlot: slot.label });
    this._clearFieldErrorIf("time_slot");
  },

  onCallSite() {
    callSitePhone(this.data.site && this.data.site.phone);
  },
  onNavSite() {
    const r = navigateToSite(this.data.site);
    if (r === "copied") this.setData({ hint: "地址已复制，粘贴到地图即可导航" });
    else if (r === "empty") this.setData({ hint: "站长暂未填写详细地址，可先拨打电话确认站点位置" });
  },
  onCopyAddr() {
    if (typeof wx.setClipboardData !== "function") return;
    wx.setClipboardData({
      data: `${this.data.site.name} ${this.data.site.addr}`,
      success: () => this.setData({ hint: "地址已复制，粘贴到地图即可导航" }),
    });
  },

  _showError(title, detail, field, summary) {
    // 单一错误出口：只在底部固定栏上方渲染一条醒目错误条（保留字段红框定位），不叠 toast / 顶部卡 / 字段重复文案
    this.setData({
      errorTitle: title,
      errorMsg: detail,
      errorSummary: summary || detail,
      errorField: field || "",
    });
  },

  clearError() {
    this.setData({ errorMsg: "", errorTitle: "", errorSummary: "", errorField: "" });
  },

  onSubmit() {
    if (this.data.submitting) return Promise.resolve();
    const picked = this._picked || {};
    const priceMap = this._priceMap || {};
    const estimatePending = !!this.data.estimatePending;
    const items = buildItems(picked, priceMap, estimatePending);
    const checkedCount = Object.keys(picked).filter((id) => priceMap[id]).length;
    if (checkedCount === 0) {
      this._showError("还差一项信息就能提交", "请先勾选要卖的品类", "", "请先勾选品类");
      this.setData({ step: 1 });
      this._setNavTitle(this._step1Title());
      return Promise.resolve();
    }
    const invalid = validateForSubmit(picked, priceMap, estimatePending);
    if (invalid || items.length === 0) {
      this._showError("还差一项信息就能提交", invalid || "请填写已选品类的估重 / 数量", "", invalid || "请补全估重");
      if (this.data.step !== 1) {
        this.setData({ step: 1 });
        this._setNavTitle(this._step1Title());
      }
      return Promise.resolve();
    }
    if (this.data.mode === "station") {
      const phone = (this.data.contact_phone || "").trim();
      if (phone && !/^1\d{10}$/.test(phone)) {
        this._showError("还差一项信息就能提交", "请填写 11 位手机号，或先清空手机号到站的报码核对", "contact_phone", "提交前请检查：联系手机号");
        return Promise.resolve();
      }
      if ((this.data.remark || "").length > 200) {
        this._showError("还差一项信息就能提交", "备注最多 200 字", "remark", "备注最多 200 字");
        return Promise.resolve();
      }
    } else {
      const v = validateBookingForm({
        mode: this.data.mode,
        address: this.data.address,
        contact_phone: this.data.contact_phone,
        slot_date: this.data.slotDate,
        time_slot: this.data.timeSlot,
        remark: this.data.remark,
      }, new Date());
      if (v) {
        const summaryMap = {
          address: "提交前请补全：详细地址",
          contact_phone: "提交前请补全：联系手机号",
          time_slot: "提交前请重选：上门时段",
          remark: "请修改：备注内容",
        };
        this._showError("还差一项信息就能提交", v.message, v.field, summaryMap[v.field] || v.message);
        return Promise.resolve();
      }
    }

    const payload = {
      type: this.data.mode === "home" ? "pickup" : "dropoff",
      time_slot: this.data.mode === "home" ? this.data.timeSlot : null,
      slot_date: this.data.mode === "home" ? this.data.slotDate : null,
      address: this.data.mode === "home" ? (this.data.address || "").trim() : null,
      contact_name: (this.data.contact_name || "").trim() || null,
      contact_phone: (this.data.contact_phone || "").trim() || null,
      remark: (this.data.remark || "").trim(),
      estimate_pending: estimatePending,
      items,
    };
    this.setData({ submitting: true, errorMsg: "", errorTitle: "", errorSummary: "", errorField: "", msg: "" });
    return request({ url: "/api/orders", method: "POST", data: payload })
      .then(() => {
        this._picked = {};
        this._phoneTouched = false;
        this._nameTouched = false;
        this._refresh();
        this.setData({ submitting: false, step: 1, address: "", addressTag: "", addrSel: MANUAL_ADDRESS, estimatePending: false });
        this._setNavTitle("卖废品");
        wx.switchTab({ url: "/pages/orders/orders" });
      })
      .catch((err) => {
        const detail = (err && err.data && err.data.detail) || "提交未成功，请稍后重试";
        const text = typeof detail === "string" ? detail : "提交未成功，请稍后重试";
        this.setData({ submitting: false });
        this._showError("提交未成功", text, "", "提交未成功，请查看提示");
      });
  },
});
