# -*- coding: utf-8 -*-
"""生成浏览器端小程序运行时托架：打包 miniprogram/**/*.js，把真实 WXML/WXSS 注入 375×812 HTML 壳。

输出目录：qa/mp-harness/dist/（已加入 .gitignore，不入库）。
原生导航栏与原生 tabBar 由壳模拟（tabBar 用真实 PNG 图标），页面 WXML 里不画假状态栏。
"""
import json
import pathlib
import re
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
MP = ROOT / "miniprogram"
HARNESS_DIR = pathlib.Path(__file__).resolve().parent
OUT = HARNESS_DIR / "dist"


def build() -> list[str]:
    OUT.mkdir(parents=True, exist_ok=True)
    app_json = json.loads((MP / "app.json").read_text(encoding="utf-8"))

    modules_js = ["const __modules = {};", "const __cache = {};"]
    for js_file in sorted(MP.rglob("*.js")):
        rel = js_file.relative_to(MP).as_posix()
        if rel.startswith("scripts/") or "test-" in rel:
            continue
        code = js_file.read_text(encoding="utf-8")
        modules_js.append(f"__modules[{json.dumps(rel)}] = function(require, module, exports) {{\n{code}\n}};")
    modules_js.append("""
function __dirOf(k) { const i = k.lastIndexOf('/'); return i < 0 ? '' : k.slice(0, i); }
function __norm(base, p) {
  const s = (base ? base + '/' : '') + p;
  const out = [];
  for (const seg of s.split('/')) {
    if (!seg || seg === '.') continue;
    if (seg === '..') out.pop(); else out.push(seg);
  }
  return out.join('/');
}
function __requireFrom(dir) {
  return function(p) {
    let key = __norm(dir, p);
    if (!key.endsWith('.js')) key += '.js';
    if (!__cache[key]) {
      const m = { exports: {} };
      __cache[key] = m;
      __modules[key](__requireFrom(__dirOf(key)), m, m.exports);
    }
    return __cache[key].exports;
  };
}
window.__requireFrom = __requireFrom;
""")
    (OUT / "modules.js").write_text("\n".join(modules_js), encoding="utf-8", newline="\n")
    shutil.copyfile(HARNESS_DIR / "runtime.js", OUT / "runtime.js")

    tabbar_cfg = app_json.get("tabBar", {})
    built = []
    for page in app_json["pages"]:
        short = page.split("/")[-1]
        wxml = (MP / f"{page}.wxml").read_text(encoding="utf-8")
        wxss = (MP / f"{page}.wxss").read_text(encoding="utf-8")
        meta_path = MP / f"{page}.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}

        css = (MP / "app.wxss").read_text(encoding="utf-8") + "\n" + wxss
        css = re.sub(r"(\d+(?:\.\d+)?)rpx", lambda m: f"{float(m.group(1)) / 2:.2f}px", css)
        css = re.sub(r"(^|[}\n\r,])\s*page\s*(?=\{)", r"\1#page-root", css)
        css = css.replace("100vh", "100%")
        # 原生导航栏（高 44px 纸白底黑字）+ 可选原生 tabBar；状态栏 24px 模拟设备时间/信号区
        base_css = """
        html, body { margin: 0; padding: 0; width: 375px; height: 812px; background: #FAFAF7;
          font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", "Microsoft YaHei", sans-serif; overflow: hidden; }
        .phone { width: 375px; height: 812px; display: flex; flex-direction: column; position: relative; overflow: hidden; background: #FAFAF7; }
        .statusbar { height: 24px; flex-shrink: 0; display: flex; align-items: center; justify-content: space-between; padding: 0 20px; font-size: 13px; font-weight: 600; color: #1A1A18; background: #FAFAF7; box-sizing: border-box; }
        .statusbar .icons { font-size: 11px; letter-spacing: 1px; }
        .navbar { height: 44px; flex-shrink: 0; display: flex; align-items: center; justify-content: center; background: #FAFAF7; border-bottom: 0.5px solid rgba(0,0,0,0.06); box-sizing: border-box; position: relative; }
        .nav-title { font-size: 16px; font-weight: 600; color: #1A1A18; }
        .nav-back { position: absolute; left: 12px; top: 10px; font-size: 24px; line-height: 24px; color: #1A1A18; }
        .capsule { position: absolute; right: 10px; top: 8px; display: flex; align-items: center; gap: 10px; border: 1px solid rgba(0,0,0,0.1); border-radius: 14px; padding: 2px 10px; font-size: 12px; color: #1A1A18; background: rgba(255,255,255,0.7); }
        .viewport-wrap { flex: 1; position: relative; transform: translateZ(0); overflow: hidden; }
        #screen-body { width: 100%; height: 100%; overflow-y: auto; position: relative; box-sizing: border-box; scrollbar-width: none; }
        #screen-body::-webkit-scrollbar { display: none; }
        #page-root { min-height: 100%; box-sizing: border-box; }
        #page-root > .page { box-sizing: border-box; min-height: 100%; }
        #page-root > .page > .body { box-sizing: border-box; }
        /* 模拟微信原生 <image> 默认 320px×240px；低 specificity 让任何显式宽高类覆盖 */
        .wx-page image, .wx-page img { display: block; }
        img { width: 320px; height: 240px; }
        button { font-family: inherit; appearance: none; -webkit-appearance: none; border: none; margin: 0; line-height: 1.4; padding: 0 12px; } button::after { border: none; }
        input, textarea { border: none; outline: none; background: transparent; font-family: inherit; padding: 0; margin: 0; box-sizing: border-box; }
        textarea { resize: none; }
        [scroll-x] { overflow-x: auto; scrollbar-width: none; } [scroll-x]::-webkit-scrollbar { display: none; }
        .tabbar { height: 54px; flex-shrink: 0; background: #FAFAF7; border-top: 0.5px solid rgba(0,0,0,0.12); display: flex; align-items: stretch; box-sizing: border-box; z-index: 50; }
        .tabbar-item { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; font-size: 11px; color: #6B6962; }
        .tabbar-item img { width: 22px; height: 22px; display: block; }
        .tabbar-item.on { color: #2F5D3A; font-weight: 600; }
        .wx-toast { position: fixed; left: 50%; top: 45%; transform: translate(-50%,-50%); background: rgba(0,0,0,0.78); color: #fff; padding: 11px 18px; border-radius: 10px; font-size: 14px; z-index: 999; max-width: 260px; text-align: center; }
        .wx-modal-mask { position: fixed; inset: 0; background: rgba(0,0,0,0.4); z-index: 998; display: flex; align-items: center; justify-content: center; }
        .wx-modal { width: 270px; background: #fff; border-radius: 14px; overflow: hidden; font-size: 15px; color: #111; text-align: center; }
        .wx-modal-t { padding: 20px 16px 8px; font-weight: 600; }
        .wx-modal-c { padding: 4px 16px 18px; color: #555; font-size: 14px; line-height: 1.5; }
        .wx-modal-b { display: flex; border-top: 0.5px solid #ddd; }
        .wx-modal-b div { flex: 1; padding: 11px 0; }
        .wx-modal-b div + div { border-left: 0.5px solid #ddd; color: #2F5D3A; font-weight: 500; }
        """

        is_tab = any(t["pagePath"] == page for t in tabbar_cfg.get("list", []))
        tab_html = ""
        if is_tab:
            items = []
            for t in tabbar_cfg["list"]:
                on = t["pagePath"] == page
                icon = t["selectedIconPath"] if on else t["iconPath"]
                items.append(
                    f'<div class="tabbar-item {"on" if on else ""}"><img src="/mp/{icon}" alt="" /><span>{t["text"]}</span></div>'
                )
            tab_html = f'<div class="tabbar">{"".join(items)}</div>'

        title = meta.get("navigationBarTitleText") or app_json.get("window", {}).get("navigationBarTitleText") or "仓笑"
        back_html = '<div class="nav-back">‹</div>' if not is_tab and not page.endswith('login') else ""

        html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8" />
<title>{title}</title>
<style>{base_css}\n{css}</style></head>
<body>
<div class="phone">
  <div class="statusbar"><span>9:41</span><span class="icons">▂▄▆ 5G ▰</span></div>
  <div class="navbar">{back_html}<div class="nav-title">{title}</div><div class="capsule">···&nbsp;|&nbsp;⊙</div></div>
  <div class="viewport-wrap">
    <div id="screen-body"><div id="page-root" class="wx-page"></div></div>
  </div>
  {tab_html}
</div>
<script src="modules.js"></script>
<script>window.__PAGE_ROUTE__ = {json.dumps(page)};</script>
<script>window.__PAGE_WXML__ = {json.dumps(wxml, ensure_ascii=False)};</script>
<script src="runtime.js"></script>
</body></html>"""
        (OUT / f"{short}.html").write_text(html, encoding="utf-8", newline="\n")
        built.append(short)
    return built


if __name__ == "__main__":
    names = build()
    print("Built HTML pages:", ", ".join(names))
