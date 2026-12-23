// 浏览器运行时托架：执行真实 Page JS + 解析真实 WXML/WXSS（仅用于 375×812 真实页面截图 QA）
// 原生导航栏 / 原生 tabBar 由 HTML 壳绘制（用真实 PNG 图标），不画进 WXML 页面代码里。
(function () {
  let pageDef = null;
  let pageInst = null;
  const storage = new Map();
  const params = new URLSearchParams(location.search);

  // 会话凭证：?token=xxx 指定；?token=none 表示无凭证（用于未登录态截图）
  const rawToken = params.get("token");
  const seedToken = rawToken === "none" ? "" : (rawToken || "mock-qa-demo");
  if (seedToken) {
    storage.set("session_token", seedToken);
    storage.set("openid", seedToken);
  }

  window.__pendingFetches = 0;
  window.__lastNav = null;
  window.__toasts = [];
  window.__wxCalls = [];
  window.__savedImage = "";
  window.__clipboardText = "王女士 青山区阳光花园 3 栋 2 单元 502 室 138 5712 8890";
  window.__autoConfirmModal = false;

  function showToastUI(title) {
    window.__toasts.push(title);
    const el = document.createElement("div");
    el.className = "wx-toast";
    el.textContent = title;
    document.getElementById("screen-body").appendChild(el);
    setTimeout(() => el.remove(), 1600);
  }

  const wxMock = {
    getStorageSync: (k) => (storage.has(k) ? storage.get(k) : ""),
    setStorageSync: (k, v) => storage.set(k, v),
    removeStorageSync: (k) => storage.delete(k),
    request(opts) {
      window.__pendingFetches += 1;
      const rawUrl = opts.url || "";
      const url = rawUrl.replace(/^https?:\/\/(localhost|127\.0\.0\.1):\d+/, location.origin);
      const method = (opts.method || "GET").toUpperCase();
      const headers = Object.assign({}, opts.header || {});
      let body;
      if (opts.data !== undefined && method !== "GET") {
        body = JSON.stringify(opts.data);
        headers["Content-Type"] = "application/json";
      }
      fetch(url, { method, headers, body })
        .then(async (r) => {
          let data;
          try { data = await r.json(); } catch (_) { data = {}; }
          if (opts.success) opts.success({ statusCode: r.status, data });
        })
        .catch((err) => { if (opts.fail) opts.fail(err); })
        .finally(() => { window.__pendingFetches -= 1; });
    },
    login(opts) { if (opts && opts.success) opts.success({ code: "qa-code" }); },
    navigateTo(opts) { window.__lastNav = { type: "navigateTo", url: opts.url }; },
    redirectTo(opts) { window.__lastNav = { type: "redirectTo", url: opts.url }; },
    reLaunch(opts) { window.__lastNav = { type: "reLaunch", url: opts.url }; },
    switchTab(opts) { window.__lastNav = { type: "switchTab", url: opts.url }; },
    showToast(opts) { showToastUI(opts.title || ""); if (opts.success) opts.success(); },
    setClipboardData(opts) { window.__clipboardText = opts.data || ""; if (opts.success) opts.success(); },
    getClipboardData(opts) { if (opts.success) opts.success({ data: window.__clipboardText }); },
    makePhoneCall(opts) { window.__wxCalls.push({ api: "makePhoneCall", phoneNumber: opts.phoneNumber }); if (opts.success) opts.success({}); },
    requestSubscribeMessage(opts) {
      window.__wxCalls.push({ api: "requestSubscribeMessage", tmplIds: (opts.tmplIds || []).slice() });
      const result = window.__mockSubscribeResult || "accept";
      const res = {};
      (opts.tmplIds || []).forEach((id) => { res[id] = result; });
      setTimeout(() => { if (opts.success) opts.success(res); }, 30);
    },
    openLocation(opts) { window.__wxCalls.push({ api: "openLocation", latitude: opts.latitude, longitude: opts.longitude }); if (opts.success) opts.success({}); },
    openSetting(opts) { window.__wxCalls.push({ api: "openSetting" }); if (opts.success) opts.success({ authSetting: { "scope.writePhotosAlbum": true } }); },
    setNavigationBarTitle(opts) {
      const el = document.querySelector(".nav-title");
      if (el && opts.title) el.textContent = opts.title;
      document.title = opts.title || "";
    },
    pageScrollTo(opts) {
      const body = document.getElementById("screen-body");
      if (body && typeof opts.scrollTop === "number") body.scrollTop = opts.scrollTop;
    },
    saveImageToPhotosAlbum(opts) {
      window.__savedImage = opts.filePath || "";
      window.__wxCalls.push({ api: "saveImageToPhotosAlbum", bytes: String(opts.filePath || "").length });
      if (opts.success) opts.success({});
    },
    canvasToTempFilePath(opts) {
      try {
        const url = opts.canvas.toDataURL("image/png");
        if (opts.success) opts.success({ tempFilePath: url });
      } catch (err) {
        if (opts.fail) opts.fail(err);
      }
    },
    createSelectorQuery() {
      const q = {
        _id: "",
        in() { return q; },
        select(sel) { q._sel = sel; return q; },
        fields() { return q; },
        exec(cb) {
          const id = (q._sel || "").replace(/^#/, "");
          const node = document.getElementById(id);
          cb([node ? { node, width: node.clientWidth, height: node.clientHeight } : null]);
        },
      };
      return q;
    },
    showModal(opts) {
      if (window.__autoConfirmModal) {
        if (opts.success) opts.success({ confirm: true, cancel: false });
        return;
      }
      const host = document.getElementById("screen-body");
      const mask = document.createElement("div");
      mask.className = "wx-modal-mask";
      mask.innerHTML = `<div class="wx-modal">
        <div class="wx-modal-t"></div><div class="wx-modal-c"></div>
        <div class="wx-modal-b"><div class="m-cancel">取消</div><div class="m-ok">确定</div></div></div>`;
      mask.querySelector(".wx-modal-t").textContent = opts.title || "";
      mask.querySelector(".wx-modal-c").textContent = opts.content || "";
      mask.querySelector(".m-ok").textContent = opts.confirmText || "确定";
      if (opts.confirmColor) mask.querySelector(".m-ok").style.color = opts.confirmColor;
      const close = (confirm) => { mask.remove(); if (opts.success) opts.success({ confirm, cancel: !confirm }); };
      mask.querySelector(".m-ok").onclick = () => close(true);
      mask.querySelector(".m-cancel").onclick = () => close(false);
      host.appendChild(mask);
    },
  };
  window.wx = wxMock;

  let appInst = null;
  window.getApp = () => appInst;
  window.getCurrentPages = () => [];
  window.App = function (def) {
    appInst = Object.assign({}, def, { globalData: Object.assign({}, def.globalData) });
  };
  window.Page = function (def) { pageDef = def; };

  // 执行 app.js（注册 App）与页面 JS
  __requireFrom("")("./app.js");
  __requireFrom("")("./" + window.__PAGE_ROUTE__ + ".js");

  function parseWXML(src) {
    const root = { tag: "__root", attrs: {}, children: [] };
    const stack = [root];
    const re = /<!--[\s\S]*?-->|<(\/?)([a-zA-Z][\w-]*)((?:\s+[\w:-]+(?:\s*=\s*(?:"[^"]*"|'[^']*'))?)*)\s*(\/?)>|([^<]+)/g;
    let m;
    while ((m = re.exec(src)) !== null) {
      if (m[0].startsWith("<!--")) continue;
      if (m[5] !== undefined) {
        if (m[5].trim()) stack[stack.length - 1].children.push({ text: m[5] });
        continue;
      }
      const closing = m[1] === "/";
      const tag = m[2];
      if (closing) {
        for (let i = stack.length - 1; i > 0; i--) {
          if (stack[i].tag === tag) { stack.length = i; break; }
        }
        continue;
      }
      const attrs = {};
      const are = /([\w:-]+)(?:="([^"]*)"|='([^']*)')?/g;
      const as = m[3] || "";
      let am;
      while ((am = are.exec(as)) !== null) {
        attrs[am[1]] = am[2] !== undefined ? am[2] : (am[3] !== undefined ? am[3] : "");
      }
      const node = { tag, attrs, children: [] };
      stack[stack.length - 1].children.push(node);
      const isVoid = tag === "input" || tag === "image" || tag === "textarea";
      if (!m[4] && !isVoid) stack.push(node);
    }
    return root;
  }

  const ast = parseWXML(window.__PAGE_WXML__);
  const GLOBALS = new Set(["Math", "Number", "String", "Boolean", "Array", "Object", "JSON", "Date", "parseInt", "parseFloat", "isNaN", "undefined", "NaN", "Infinity", "console"]);

  function evalExpr(expr, scope) {
    const proxy = new Proxy(scope, {
      has(target, prop) {
        if (typeof prop === "symbol" || GLOBALS.has(prop)) return false;
        return true;
      },
      get(target, prop) {
        let cur = target;
        while (cur) {
          if (Object.prototype.hasOwnProperty.call(cur, prop)) return cur[prop];
          cur = Object.getPrototypeOf(cur);
        }
        return undefined;
      },
    });
    return new Function("$scope", "with($scope){ return (" + expr + "); }")(proxy);
  }

  function rawValue(str, scope) {
    if (typeof str !== "string") return str;
    const m = str.match(/^\s*\{\{([\s\S]*)\}\}\s*$/);
    if (m && (str.match(/\{\{/g) || []).length === 1) return evalExpr(m[1], scope);
    return interp(str, scope);
  }

  function interp(str, scope) {
    if (!str.includes("{{")) return str;
    if (/^\s*\{\{[\s\S]*\}\}\s*$/.test(str) && (str.match(/\{\{/g) || []).length === 1) {
      return evalExpr(str.trim().slice(2, -2), scope);
    }
    return str.replace(/\{\{([\s\S]*?)\}\}/g, (_, e) => {
      const v = evalExpr(e, scope);
      return v === undefined || v === null ? "" : String(v);
    });
  }

  const TAG_MAP = { view: "div", text: "span", block: "div", image: "img", input: "input", textarea: "textarea", button: "button", canvas: "canvas", "scroll-view": "div" };

  function renderNode(node, scope, path) {
    const attrs = node.attrs || {};
    const tag = TAG_MAP[node.tag] || "div";
    const el = document.createElement(tag);
    el.setAttribute("data-path", path);
    if (node.tag === "block") el.style.display = "contents";
    if (node.tag === "button") el.type = "button";

    for (const [k, v] of Object.entries(attrs)) {
      if (k.startsWith("wx:")) continue;
      if (k.startsWith("bind") || k.startsWith("catch")) continue;
      if (k === "class") el.className = String(interp(v, scope));
      else if (k === "style") el.setAttribute("style", String(interp(v, scope) || ""));
      else if (k === "id") el.id = String(interp(v, scope) || "");
      else if (k === "value") {
        const val = rawValue(v, scope);
        el.value = val === undefined || val === null ? "" : String(val);
      } else if (k === "src") {
        const val = String(interp(v, scope) || "");
        el.src = val.startsWith("/assets/") ? location.origin + "/mp" + val : val;
      } else if (k === "type") {
        if (tag === "input") el.type = v === "digit" ? "text" : (v === "number" ? "number" : v);
        if (tag === "input" && v === "digit") el.setAttribute("inputmode", "decimal");
      } else if (k === "disabled") {
        el.disabled = !!rawValue(v, scope);
      } else if (k === "placeholder") {
        el.placeholder = String(interp(v, scope) || "");
      } else if (k === "scroll-y") {
        if (rawValue(v, scope) || v === "") {
          el.style.overflowY = "auto";
          el.style.webkitOverflowScrolling = "touch";
        }
      }
    }

    const mkEvent = (detailExtra) => (e) => {
      const dataset = {};
      for (const [k, v] of Object.entries(attrs)) {
        if (k.startsWith("data-")) {
          const raw = rawValue(v, scope);
          dataset[k.slice(5)] = raw;
        }
      }
      return { currentTarget: { dataset }, target: { dataset }, detail: detailExtra ? detailExtra(e, el) : {} };
    };

    for (const [k, v] of Object.entries(attrs)) {
      if (k === "bindtap" || k === "catchtap") {
        el.addEventListener("click", (e) => {
          if (k === "catchtap") e.stopPropagation();
          const fn = pageInst[v];
          if (typeof fn === "function") fn.call(pageInst, mkEvent(null)(e));
        });
      } else if (k === "bindinput") {
        el.addEventListener("input", (e) => {
          const fn = pageInst[v];
          if (typeof fn === "function") fn.call(pageInst, mkEvent((ev, target) => ({ value: target.value }))(e));
        });
      } else if (k === "bindconfirm") {
        el.addEventListener("keydown", (e) => {
          if (e.key === "Enter") {
            const fn = pageInst[v];
            if (typeof fn === "function") fn.call(pageInst, mkEvent((ev, target) => ({ value: target.value }))(e));
          }
        });
      }
    }

    if (node.tag !== "input" && node.tag !== "image" && node.tag !== "textarea") {
      appendChildren(el, node.children, scope, path);
    }
    return el;
  }

  function appendChildren(parentEl, children, scope, path) {
    let chainMatched = false;
    let inChain = false;
    children.forEach((child, idx) => {
      if (child.text !== undefined) {
        if (child.text.trim() === "") return;
        parentEl.appendChild(document.createTextNode(interp(child.text, scope)));
        inChain = false;
        return;
      }
      const a = child.attrs || {};
      if ("wx:if" in a) {
        const ok = !!rawValue(a["wx:if"], scope);
        chainMatched = ok; inChain = true;
        if (ok) parentEl.appendChild(renderNode(stripAttr(child, "wx:if"), scope, path + "." + idx));
        return;
      }
      if ("wx:elif" in a) {
        if (inChain && !chainMatched) {
          const ok = !!rawValue(a["wx:elif"], scope);
          chainMatched = ok;
          if (ok) parentEl.appendChild(renderNode(stripAttr(child, "wx:elif"), scope, path + "." + idx));
        }
        return;
      }
      if ("wx:else" in a) {
        if (inChain && !chainMatched) parentEl.appendChild(renderNode(stripAttr(child, "wx:else"), scope, path + "." + idx));
        chainMatched = true;
        return;
      }
      inChain = false;
      if ("wx:for" in a) {
        const arr = rawValue(a["wx:for"], scope) || [];
        const itemName = a["wx:for-item"] || "item";
        const indexName = a["wx:for-index"] || "index";
        Array.from(arr).forEach((it, i) => {
          const childScope = Object.create(scope);
          childScope[itemName] = it;
          childScope[indexName] = i;
          parentEl.appendChild(renderNode(stripAttr(stripAttr(child, "wx:for"), "wx:key"), childScope, path + "." + idx + "_" + i));
        });
      } else {
        parentEl.appendChild(renderNode(child, scope, path + "." + idx));
      }
    });
  }

  function stripAttr(n, k) { const a = Object.assign({}, n.attrs); delete a[k]; return Object.assign({}, n, { attrs: a }); }

  let lastScrollInto = "";
  function render() {
    const root = document.getElementById("page-root");
    const active = document.activeElement;
    const activePath = active && root.contains(active) ? active.getAttribute("data-path") : null;
    const selStart = active && active.selectionStart !== undefined ? active.selectionStart : null;
    const selEnd = active && active.selectionEnd !== undefined ? active.selectionEnd : null;
    const body = document.getElementById("screen-body");
    const prevScroll = body.scrollTop;

    root.innerHTML = "";
    appendChildren(root, ast.children, pageInst.data, "0");

    body.scrollTop = prevScroll;
    if (pageInst.data.scrollInto && pageInst.data.scrollInto !== lastScrollInto) {
      lastScrollInto = pageInst.data.scrollInto;
      const target = document.getElementById(lastScrollInto);
      if (target) body.scrollTop = target.offsetTop;
    }
    if (activePath) {
      const el = root.querySelector(`[data-path="${activePath}"]`);
      if (el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA")) {
        el.focus();
        try { el.setSelectionRange(selStart, selEnd); } catch (_) {}
      }
    }
  }

  function deepSet(obj, keyPath, val) {
    const parts = keyPath.split(".");
    let cur = obj;
    for (let i = 0; i < parts.length - 1; i++) {
      const k = parts[i];
      if (cur[k] === undefined || cur[k] === null) cur[k] = /^\d+$/.test(parts[i + 1]) ? [] : {};
      cur = cur[k];
    }
    cur[parts[parts.length - 1]] = val;
  }

  function startPage() {
    if (params.get("mock") === "0") {
      // 截图用：强制真实模式（不自动播种 mock 身份），用于登录页未登录态与真实 503 错误链
      try { __requireFrom("")("./config.js").MOCK_LOGIN = false; } catch (_) {}
    }
    if (appInst && typeof appInst.onLaunch === "function") {
      try { appInst.onLaunch(); } catch (e) { console.warn(e); }
    }
    const inst = Object.create(pageDef);
    inst.data = JSON.parse(JSON.stringify(pageDef.data));
    inst.setData = function (patch, cb) {
      for (const [k, v] of Object.entries(patch || {})) deepSet(this.data, k, v);
      render();
      if (cb) cb();
    };
    pageInst = inst;
    window.__page = inst;
    window.__refresh = render;
    const query = {};
    params.forEach((v, k) => { if (k !== "token") query[k] = v; });
    if (typeof inst.onLoad === "function") inst.onLoad(query);
    if (typeof inst.onShow === "function") inst.onShow();
    render();
  }

  window.__idle = function (timeoutMs = 8000) {
    const start = Date.now();
    return new Promise((resolve) => {
      function check() {
        if (window.__pendingFetches === 0) {
          setTimeout(() => {
            if (window.__pendingFetches === 0 || Date.now() - start > timeoutMs) resolve();
            else check();
          }, 150);
        } else if (Date.now() - start > timeoutMs) resolve();
        else setTimeout(check, 60);
      }
      check();
    });
  };

  startPage();
})();
