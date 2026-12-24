import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const mpRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const pagesRoot = path.join(mpRoot, "pages");
const appWxss = fs.readFileSync(path.join(mpRoot, "app.wxss"), "utf8");

// 微信原生 <image> 默认尺寸 320px×240px：未显式给出 width/height 的 class 会撑破父容器。
// 规则：页面 <image> 上每个静态 class 都必须在 app.wxss 或本页 wxss 中解析出明确宽高。
function classSizeMap(rawCss) {
  const css = rawCss.replace(/\/\*[\s\S]*?\*\//g, "");
  const map = new Map();
  const ruleRe = /([^{}]+)\{([^{}]*)\}/g;
  let m;
  while ((m = ruleRe.exec(css)) !== null) {
    const selectors = m[1].split(",").map((s) => s.trim());
    const body = m[2];
    const hasW = /(?:^|;|\s)width\s*:\s*[^;]+/.test(body);
    const hasH = /(?:^|;|\s)height\s*:\s*[^;]+/.test(body);
    for (const sel of selectors) {
      const singleClass = sel.match(/^\.([A-Za-z0-9_-]+)$/);
      if (!singleClass) continue;
      const cls = singleClass[1];
      const prev = map.get(cls) || { w: false, h: false };
      map.set(cls, { w: prev.w || hasW, h: prev.h || hasH });
    }
  }
  return map;
}

const globalSizes = classSizeMap(appWxss);
assert.equal(globalSizes.get("ic-sm")?.w && globalSizes.get("ic-sm")?.h, true, "app.wxss 须全局定义 .ic-sm 宽高");
assert.equal(globalSizes.get("ic-xs")?.w && globalSizes.get("ic-xs")?.h, true, "app.wxss 须全局定义 .ic-xs 宽高");

const dirs = fs.readdirSync(pagesRoot, { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => d.name);
let checkedImages = 0;
const failures = [];

for (const dir of dirs) {
  const wxmlPath = path.join(pagesRoot, dir, `${dir}.wxml`);
  if (!fs.existsSync(wxmlPath)) continue;
  const wxml = fs.readFileSync(wxmlPath, "utf8");
  const wxssPath = path.join(pagesRoot, dir, `${dir}.wxss`);
  const wxss = fs.existsSync(wxssPath) ? fs.readFileSync(wxssPath, "utf8") : "";
  const localSizes = classSizeMap(wxss);

  const tagRe = /<image\b[^>]*>/g;
  let tm;
  while ((tm = tagRe.exec(wxml)) !== null) {
    checkedImages++;
    const tag = tm[0];
    const cm = tag.match(/\bclass="([^"]*)"/);
    const rawCls = cm ? cm[1] : "";
    const staticClasses = rawCls.replace(/\{\{.*?\}\}/g, " ").split(/\s+/).filter(Boolean);
    if (staticClasses.length === 0) {
      failures.push(`${dir}: <image> 缺少静态尺寸 class -> ${tag.slice(0, 100)}`);
      continue;
    }
    const missing = staticClasses.filter((c) => {
      const g = globalSizes.get(c) || { w: false, h: false };
      const l = localSizes.get(c) || { w: false, h: false };
      return !(g.w || l.w) || !(g.h || l.h);
    });
    if (missing.length > 0) {
      failures.push(`${dir}: 图片 class 缺宽高 [${missing.join(", ")}]（微信原生默认 320×240 会撑破布局）-> ${tag.slice(0, 90)}`);
    }
  }
}

assert.deepEqual(failures, [], `发现未显式声明宽高的 <image>：\n${failures.join("\n")}`);
console.log(`PASS test-image-size-rules: ${checkedImages} 个 <image> 全部具有显式宽高类`);
