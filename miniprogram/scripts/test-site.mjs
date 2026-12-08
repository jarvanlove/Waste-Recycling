// siteOf 回退/命中断言：node 直接运行
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const config = require("../config.js");
const { siteOf } = require("../utils/site.js");

// 未拉取（globalData.site 为 null/undefined）→ 回退本地常量
assert.strictEqual(siteOf({ site: null }), config.SITE);
assert.strictEqual(siteOf({}), config.SITE);
assert.strictEqual(siteOf(undefined), config.SITE);

// 已拉取 → 用服务端单例（含 phone 字段）
const remote = { name: "验收站", hours: "每天 9:00–18:00", addr: "测试路 1 号", phone: "13000000000" };
assert.strictEqual(siteOf({ site: remote }), remote);

console.log("OK: siteOf 断言通过");
