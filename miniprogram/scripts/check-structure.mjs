// 小程序骨架结构检查：页面四件套 + tabBar 约束
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const appJson = JSON.parse(readFileSync(join(root, "app.json"), "utf8"));

let failed = false;
const fail = (msg) => {
  failed = true;
  console.error(`FAIL: ${msg}`);
};

for (const page of appJson.pages ?? []) {
  for (const ext of [".js", ".json", ".wxml", ".wxss"]) {
    const file = join(root, page + ext);
    if (!existsSync(file)) fail(`缺少文件 ${page}${ext}`);
  }
}

// WXSS 不支持 // 注释（仅 /* */），会导致开发者工具编译失败
const wxssFiles = [
  join(root, "app.wxss"),
  ...appJson.pages.map((p) => join(root, `${p}.wxss`)),
];
for (const file of wxssFiles) {
  if (existsSync(file) && readFileSync(file, "utf8").includes("//")) {
    fail(`${file} 含 WXSS 不支持的 // 注释`);
  }
}

const tabBar = appJson.tabBar?.list ?? [];
if (tabBar.length < 2 || tabBar.length > 5) {
  fail(`tabBar 应为 2-5 项，实际 ${tabBar.length}`);
}
if (appJson.tabBar?.selectedColor?.toLowerCase() !== "#2f5d3a") {
  fail(`selectedColor 应为 #2F5D3A，实际 ${appJson.tabBar?.selectedColor}`);
}
// 刀3：原生 tabBar 必须有本地 PNG 图标文件（iconPath 不支持 SVG）
for (const item of tabBar) {
  for (const key of ["iconPath", "selectedIconPath"]) {
    const rel = item[key];
    if (!rel || !existsSync(join(root, rel))) fail(`tabBar ${item.pagePath} 缺少有效 ${key} 文件`);
  }
}
// 刀3：禁 emoji 图标与原生弹窗外的原生按钮默认边框残留
for (const p of appJson.pages) {
  const w = readFileSync(join(root, `${p}.wxml`), "utf8");
  if (/[\u{1F300}-\u{1FAFF}]/u.test(w)) fail(`${p}.wxml 含 emoji 图标（违反自绘图标铁律）`);
}

// 0.12.0 审查锚：下单页选品必须按 category_id 绑定（data-id），不允许回退 name 键——
// 页面级测试直注 dataset 绕不过 wxml，此处静态钉死绑定（同名品类防串的最后防线）
const sellWxml = readFileSync(join(root, "pages/sell/sell.wxml"), "utf8");
for (const evt of ["bindtap=\"onToggle\"", "bindinput=\"onQtyInput\""]) {
  const re = new RegExp(`data-id=\\s*"[^"]*"[^>]*${evt.replace("\"", "\\\"")}|${evt.replace("\"", "\\\"")}[^>]*data-id=`, "s");
  if (!re.test(sellWxml)) fail(`sell.wxml 的 ${evt} 行必须携带 data-id 绑定`);
}
if (sellWxml.includes("data-name=")) fail("sell.wxml 残留 data-name 绑定（0.12.0 起键为 category_id）");
const moversKey = sellWxml.match(/wx:for="\{\{movers\}\}"\s*wx:key="(\w+)"/);
if (!moversKey || moversKey[1] !== "category_id") fail("movers 列表 wx:key 应为 category_id（同名品类防 key 冲突）");

// 0.13.0 锚：登录页必须注册进 app.json 且带登录按钮绑定（防页面被摘出路由后测试仍绿）
const loginWxml = readFileSync(join(root, "pages/login/login.wxml"), "utf8");
if (!appJson.pages.includes("pages/login/login")) fail("app.json 未注册 pages/login/login");
if (!loginWxml.includes("bindtap=\"onLogin\"")) fail("login.wxml 缺少 bindtap=\"onLogin\" 登录按钮");
if (!loginWxml.includes("仓笑")) fail("login.wxml 应展示品牌名「仓笑」");

if (failed) process.exit(1);
console.log("OK: 骨架结构检查通过");
