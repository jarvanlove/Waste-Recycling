const { request } = require("../../utils/request.js");
const { statusMeta, typeLabel, detailHeroLine, buildTimeline, qtyDetailText, phoneTail, vcodeList, discountAmountText, settleMethodText } = require("../../utils/order-view.js");
const { buildReceiptModel, layoutReceipt, drawReceiptOps } = require("../../utils/receipt-image.js");
const { callSitePhone } = require("../../utils/site-actions.js");
const { siteOf, loadSite } = require("../../utils/site.js");
const { ICONS } = require("../../utils/icons.js");
const { getTemplateIds, requestSubscribe } = require("../../utils/notify.js");

function money2(v) {
  const n = Number(v);
  return Number.isFinite(n) ? n.toFixed(2) : "0.00";
}

Page({
  data: {
    icons: ICONS,
    view: null,
    site: null,
    loading: true,
    loadFailed: false,
    cancelling: false,
    savingImage: false,
    canNotify: false,
    subscribing: false,
  },

  onLoad(options) {
    this._id = options && options.id;
  },

  onShow() {
    const app = typeof getApp === "function" ? getApp() : null;
    this._site = siteOf(app ? app.globalData : null);
    this.setData({ site: this._site, canNotify: getTemplateIds(this._site).length > 0 });
    if (app && app.globalData) {
      loadSite(app.globalData).then((fresh) => {
        if (!fresh) return;
        this._site = fresh;
        const view = this.data.view;
        if (view && view.receiptModel && this._order) {
          this.setData({ site: fresh, canNotify: getTemplateIds(fresh).length > 0, "view.receiptModel": buildReceiptModel(this._order, fresh) });
        } else {
          this.setData({ site: fresh, canNotify: getTemplateIds(fresh).length > 0 });
        }
      }).catch(() => {});
    }
    this.loadOrder();
  },

  loadOrder() {
    if (!this._id) {
      this.setData({ loading: false, loadFailed: true });
      return Promise.resolve();
    }
    const seq = (this._reqSeq = (this._reqSeq || 0) + 1);
    this.setData({ loading: true, loadFailed: false });
    return request({ url: `/api/orders/${this._id}` })
      .then((order) => {
        if (seq !== this._reqSeq) return;
        const site = this._site || null;
        const meta = statusMeta(order.status);
        const isDone = order.status === "done";
        const isCancel = order.status === "cancelled";
        const gross = order.gross_amount != null
          ? Number(order.gross_amount)
          : (order.items || []).reduce((acc, it) => acc + (Number(it.amount) || 0), 0);
        const paid = isDone ? (order.settled_amount != null ? order.settled_amount : order.total_estimated) : order.total_estimated;
        const methodText = settleMethodText(order.settle_method);
        const receiptModel = (isDone || order.settled_amount != null) ? buildReceiptModel(order, site) : null;
        this._order = order;
        let heroTitle = meta.label;
        const isCredit = order.settle_method === "credit";
        if (isDone) heroTitle = isCredit ? "已完成" : "已完成　货款已结清";
        else if (order.status === "accepted") heroTitle = order.type === "pickup" ? "已接单　师傅按时上门" : "已接单　到站报码称重";
        else if (isCancel) heroTitle = "订单已取消";

        this.setData({
          view: {
            id: order.id,
            status: order.status,
            statusLabel: meta.label,
            isDone,
            isCancel,
            canCancel: order.status === "pending",
            heroTitle,
            heroLine: detailHeroLine(order),
            typeText: typeLabel(order),
            no: order.order_no,
            vcode: vcodeList(order.verify_code),
            tail: phoneTail(order.contact_phone),
            timeline: buildTimeline(order),
            rows: (order.items || []).map((it) => ({
              category_name: it.category_name,
              qtyText: qtyDetailText(it),
              amount: (it.pricing_type !== "unit" && it.weight == null && !isDone) ? "待实称" : `¥${money2(it.amount)}`,
            })),
            showGross: isDone && (gross > 0 || (order.discount_amount != null)),
            grossText: `¥${money2(gross)}`,
            discountText: discountAmountText(order),
            totalLabel: isDone ? (isCredit ? "赊账应付" : "实收金额") : (order.estimate_pending ? "现场称重定价" : "预估合计"),
            isCredit,
            totalText: (!isDone && order.estimate_pending && Number(paid || 0) === 0) ? "按实称为准" : `¥${money2(paid)}`,
            methodText,
            settledTimeText: receiptModel ? receiptModel.timeText : "",
            remark: order.remark || "",
            address: order.address || "",
            receiptModel,
          },
          loading: false,
          loadFailed: false,
        });
      })
      .catch(() => {
        if (seq !== this._reqSeq) return;
        this.setData({ view: null, loading: false, loadFailed: true });
      });
  },

  goSellAgain() {
    wx.navigateTo({ url: "/pages/sell/sell" });
  },

  onCallSite() {
    callSitePhone(this.data.site && this.data.site.phone);
  },

  onCopyCode() {
    if (!this.data.view || !this.data.view.vcode.length) return;
    if (typeof wx.setClipboardData === "function") {
      wx.setClipboardData({
        data: this.data.view.vcode.join(""),
        success: () => { if (typeof wx.showToast === "function") wx.showToast({ title: "核销码已复制", icon: "none" }); },
      });
    }
  },

  onEnableNotify() {
    if (this.data.subscribing) return Promise.resolve({ subscribed: 0 });
    this.setData({ subscribing: true });
    const app = typeof getApp === "function" ? getApp() : null;
    return requestSubscribe({ site: this._site || siteOf(app ? app.globalData : null) })
      .then((res) => {
        this.setData({ subscribing: false });
        if (typeof wx.showToast === "function") {
          const title = res.subscribed > 0
            ? "已开启微信提醒"
            : res.reason === "unavailable" ? "站点暂未开通通知提醒" : "未开启通知，可稍后再试";
          wx.showToast({ title, icon: "none" });
        }
        return res;
      });
  },

  onCancel() {
    if (this.data.cancelling || !this.data.view) return Promise.resolve();
    return new Promise((resolve) => {
      wx.showModal({
        title: "取消订单",
        content: "确定取消这一单吗？",
        confirmColor: "#2F5D3A",
        success: (res) => {
          if (!res.confirm) { resolve(); return; }
          this.setData({ cancelling: true });
          request({ url: `/api/orders/${this._id}/cancel`, method: "POST" })
            .then(() => {
              this.setData({ cancelling: false });
              return this.loadOrder();
            })
            .then(() => resolve())
            .catch((err) => {
              const detail = err && err.data && err.data.detail;
              this.setData({ cancelling: false });
              if (typeof wx.showToast === "function") {
                wx.showToast({ title: typeof detail === "string" ? detail : "取消失败，请稍后重试", icon: "none" });
              }
              resolve();
            });
        },
        fail: () => resolve(),
      });
    });
  },

  onShareAppMessage() {
    return {
      title: "仓笑电子结算单 · 明码实价心里有数",
      path: this.data.view ? `/pages/order-detail/order-detail?id=${this.data.view.id}` : "/pages/home/home",
    };
  },

  onSaveReceipt() {
    const model = this.data.view && this.data.view.receiptModel;
    if (!model || this.data.savingImage) return Promise.resolve();
    if (typeof wx.createSelectorQuery !== "function") {
      if (typeof wx.showToast === "function") wx.showToast({ title: "当前环境不支持生成图片", icon: "none" });
      return Promise.resolve();
    }
    this.setData({ savingImage: true });
    const layout = layoutReceipt(model);
    return new Promise((resolve) => {
      wx.createSelectorQuery()
        .in(this)
        .select("#receiptCanvas")
        .fields({ node: true, size: true })
        .exec((res) => {
          const node = res && res[0] && res[0].node;
          if (!node) {
            this.setData({ savingImage: false });
            if (typeof wx.showToast === "function") wx.showToast({ title: "画布未就绪，请稍后再试", icon: "none" });
            resolve();
            return;
          }
          node.width = layout.width;
          node.height = layout.height;
          const ctx = node.getContext("2d");
          drawReceiptOps(ctx, layout);
          wx.canvasToTempFilePath({
            canvas: node,
            width: layout.width,
            height: layout.height,
            destWidth: layout.width,
            destHeight: layout.height,
            success: (r) => {
              this._saveToAlbum(r.tempFilePath).then(resolve);
            },
            fail: () => {
              this.setData({ savingImage: false });
              if (typeof wx.showToast === "function") wx.showToast({ title: "生成图片失败，请重试", icon: "none" });
              resolve();
            },
          }, this);
        });
    });
  },

  _saveToAlbum(filePath) {
    return new Promise((resolve) => {
      wx.saveImageToPhotosAlbum({
        filePath,
        success: () => {
          this.setData({ savingImage: false });
          if (typeof wx.showToast === "function") wx.showToast({ title: "已保存到相册", icon: "success" });
          resolve(true);
        },
        fail: (err) => {
          const msg = (err && err.errMsg) || "";
          if (/auth deny|authorize|permission/i.test(msg) && typeof wx.showModal === "function") {
            wx.showModal({
              title: "需要相册权限",
              content: "保存电子结算单需要允许写入相册，请在设置中开启后重试。",
              confirmText: "去设置",
              confirmColor: "#2F5D3A",
              success: (m) => {
                if (!m.confirm || typeof wx.openSetting !== "function") {
                  this.setData({ savingImage: false });
                  resolve(false);
                  return;
                }
                wx.openSetting({
                  success: (s) => {
                    if (s.authSetting && s.authSetting["scope.writePhotosAlbum"]) {
                      this._saveToAlbum(filePath).then(resolve);
                    } else {
                      this.setData({ savingImage: false });
                      resolve(false);
                    }
                  },
                  fail: () => { this.setData({ savingImage: false }); resolve(false); },
                });
              },
              fail: () => { this.setData({ savingImage: false }); resolve(false); },
            });
          } else {
            this.setData({ savingImage: false });
            if (typeof wx.showToast === "function") wx.showToast({ title: "保存失败，请重试", icon: "none" });
            resolve(false);
          }
        },
      });
    });
  },
});
