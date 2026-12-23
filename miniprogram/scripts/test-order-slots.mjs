// 下单时段、步进器、粘贴地址拆解与预约校验纯函数断言（node 直跑）
import assert from "node:assert";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const form = require("../utils/order-form.js");
const {
  SLOT_DEFS, stepQty, buildDateOptions, buildSlotsForDate, defaultBookingSelection,
  parsePastedAddress, addressFieldsFromBook, validateBookingForm, formatPhoneDisplay,
} = form;

// 三档白名单与后端 ALLOWED_SLOTS 对齐（en dash –）
assert.deepStrictEqual(SLOT_DEFS.map((s) => s.label), ["09:00–12:00", "14:00–17:00", "18:00–20:00"]);

// stepQty：每次 ±0.5kg（按件 ±1），不为负不回到 0
let picked = { 1: "12.5" };
assert.deepStrictEqual(stepQty(picked, 1, 1, false), { 1: "13" });
assert.deepStrictEqual(stepQty(picked, 1, -1, false), { 1: "12" });
assert.deepStrictEqual(stepQty({}, 1, 1, false), { 1: "0.5" }, "空值点 + 落到 0.5kg");
assert.deepStrictEqual(stepQty({ 1: "0.5" }, 1, -1, false), { 1: "0.5" }, "最小保持 0.5kg 不归零");
assert.deepStrictEqual(stepQty({ 2: "1" }, 2, -1, true), { 2: "1" }, "按件最小 1 件");
assert.deepStrictEqual(stepQty({ 2: "2" }, 2, 1, true), { 2: "3" });

// buildDateOptions：今天/明天/后天 + M月D日，本地时区不串 UTC
const now = new Date(2026, 11, 23, 13, 0, 0); // 2026-12-23 13:00 本地
const dates = buildDateOptions(now);
assert.deepStrictEqual(dates.map((d) => d.label), ["今天", "明天", "后天"]);
assert.deepStrictEqual(dates.map((d) => d.subLabel), ["12月23日", "12月24日", "12月25日"]);
assert.deepStrictEqual(dates.map((d) => d.date), ["2026-12-23", "2026-12-24", "2026-12-25"]);

// buildSlotsForDate：13:00 时上午 09:00 已过，下午/晚上可约；明天全部可约
const slotsToday = buildSlotsForDate("2026-12-23", now);
assert.deepStrictEqual(slotsToday.map((s) => s.available), [false, true, true]);
assert.strictEqual(slotsToday[0].subText, "上午　已过");
assert.strictEqual(slotsToday[1].subText, "下午　可约");
assert.deepStrictEqual(buildSlotsForDate("2026-12-24", now).map((s) => s.available), [true, true, true]);
// 边界：恰好等于开始时间也算已过（与后端 start <= now 422 一致）
assert.strictEqual(buildSlotsForDate("2026-12-23", new Date(2026, 11, 23, 14, 0, 0))[1].available, false);
// 不跨日全过也永远给得出默认未过档
const lateNow = new Date(2026, 11, 23, 23, 30, 0);
const defLate = defaultBookingSelection(lateNow);
assert.strictEqual(defLate.dateIndex, 1, "今天全过默认落到明天");
assert.strictEqual(defLate.timeSlot, "09:00–12:00");
assert.deepStrictEqual(defaultBookingSelection(now), { dateIndex: 0, slotDate: "2026-12-23", timeSlot: "14:00–17:00" });

// parsePastedAddress：微信整段粘贴自动拆手机号、姓名、详细地址
assert.deepStrictEqual(
  parsePastedAddress("王女士 13857128890 青山区阳光花园3栋2单元502"),
  { text: "青山区阳光花园3栋2单元502", contact_name: "王女士", phone: "13857128890" },
);
assert.deepStrictEqual(
  parsePastedAddress("青山区建设一路128号 陈女士 139-0000-1234".replace("-", "").replace("-", "")),
  { text: "青山区建设一路128号", contact_name: "陈女士", phone: "13900001234" },
);
const spaced = parsePastedAddress("138 5712 8890 阳光花园 3 栋 502");
assert.strictEqual(spaced.phone, "13857128890");
assert.strictEqual(spaced.contact_name, "");
assert.ok(spaced.text.includes("阳光花园"), "详细地址保留：" + spaced.text);
const nameAfterPhone = parsePastedAddress("李先生，13612345678，和平大道66号1栋301");
assert.strictEqual(nameAfterPhone.phone, "13612345678");
assert.strictEqual(nameAfterPhone.contact_name, "李先生");
assert.ok(nameAfterPhone.text.includes("和平大道66号1栋301"), nameAfterPhone.text);

// addressFieldsFromBook：新版 contact_name/phone 优先，旧 contact 兜底拆
assert.deepStrictEqual(
  addressFieldsFromBook({ tag: "家", text: "建设一路128号", contact: "", contact_name: "王女士", phone: "13857128890" }),
  { text: "建设一路128号", contact_name: "王女士", phone: "13857128890" },
);
assert.deepStrictEqual(
  addressFieldsFromBook({ tag: "家", text: "建设一路128号", contact: "陈女士 · 13800003721", contact_name: "", phone: "" }),
  { text: "建设一路128号", contact_name: "陈女士", phone: "13800003721" },
);

// validateBookingForm：上门强制手机号/详细地址/未过时段；备注 ≤200；送到站不强制地址电话
const okForm = { mode: "home", address: "阳光花园3栋502", contact_phone: "13857128890", slot_date: "2026-12-23", time_slot: "14:00–17:00", remark: "" };
assert.strictEqual(validateBookingForm(okForm, now), null);
assert.strictEqual(validateBookingForm({ ...okForm, contact_phone: "" }, now).field, "contact_phone");
assert.strictEqual(validateBookingForm({ ...okForm, contact_phone: "12345" }, now).field, "contact_phone");
assert.strictEqual(validateBookingForm({ ...okForm, address: "  " }, now).field, "address");
assert.strictEqual(validateBookingForm({ ...okForm, time_slot: "09:00–12:00" }, now).field, "time_slot");
assert.strictEqual(validateBookingForm({ ...okForm, time_slot: "15:00–16:00" }, now).field, "time_slot");
assert.strictEqual(validateBookingForm({ ...okForm, remark: "备".repeat(201) }, now).field, "remark");
assert.strictEqual(validateBookingForm({ mode: "station", remark: "" }, now), null);

// formatPhoneDisplay：11 位手机号 3-4-4 空格分组（仅展示）
assert.strictEqual(formatPhoneDisplay("13857128890"), "138 5712 8890");
assert.strictEqual(formatPhoneDisplay(""), "");

console.log("OK: order-slots 断言通过");

// 追加：姓名在整段最前（手机号在最后）也能拆出姓名
{
  const { parsePastedAddress } = require("../utils/order-form.js");
  const r = parsePastedAddress("王女士 阳光花园3栋2单元502室 138 5712 8890");
  assert.strictEqual(r.contact_name, "王女士");
  assert.strictEqual(r.phone, "13857128890");
  assert.ok(r.text.indexOf("阳光花园") >= 0 && r.text.indexOf("王女士") === -1);
}
console.log("OK: order-slots 追加用例通过");
