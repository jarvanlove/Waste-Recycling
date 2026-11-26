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

if (failed) process.exit(1);
console.log("OK: 骨架结构检查通过");
