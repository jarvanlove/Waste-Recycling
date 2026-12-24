import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

const TODAY = vi.hoisted(() => ({
  date: "2026-12-03",
  effective_date: "2026-12-03",
  items: [
    { category_id: 1, category_name: "纸板", parent_name: "纸类", pricing_type: "weight", unit_price: "0.80", prev_price: "0.70", unit: "kg" },
    { category_id: 2, category_name: "旧空调", parent_name: "家电", pricing_type: "unit", unit_price: "150.00", prev_price: null, unit: "台" },
  ],
}));

const PRELOAD_ORDER = vi.hoisted(() => ({
  id: 12, order_no: "R20261203-0012", type: "pickup", status: "accepted",
  time_slot: "明天上午 9:00–12:00", address: "梧桐里 12 号 301",
  created_at: "2026-12-03T08:00:00", summary: "旧空调 ×1", total_estimated: "140.00",
  settled_amount: null,
  // 下单时快照价 140.00，今日价目已调到 150.00 —— 结算必须按称重日价
  contact_name: "赵师傅", contact_phone: "13912345678", verify_code: "668899",
  remark: "冰箱后面还有一台旧风扇一起带走",
  items: [{ category_id: 2, category_name: "旧空调", pricing_type: "unit", weight: null, quantity: 1, unit_price: "140.00", amount: "140.00", unit: "台" }],
}));

vi.mock("../../api/prices", () => ({
  fetchTodayPrices: vi.fn().mockResolvedValue(TODAY),
}));

vi.mock("../../api/settlements", () => ({
  createSettlement: vi.fn().mockResolvedValue({
    id: 555, order_id: 99, order_no: "R20261203-0099", amount: "4.44", method: "wechat_transfer",
  }),
  voidSettlement: vi.fn().mockResolvedValue({
    settlement_id: 555, voided_at: "2026-12-24T15:00:00", order_id: 99, order_status: "cancelled", amount: "4.44",
  }),
  fetchTodaySummary: vi.fn().mockResolvedValue({ count: 3, total: "261.00" }),
}));

const BOARD_MOCK = vi.hoisted(() => ({
  pending: [
    { id: 31, order_no: "R20261203-0031", type: "pickup", status: "pending", summary: "纸板 12kg", contact_phone: "13711112222" },
  ],
  accepted: [PRELOAD_ORDER],
  done_today: [],
  today_settled_count: 0,
  today_settled_total: "0",
}));

vi.mock("../../api/orders", () => ({
  fetchAdminOrder: vi.fn().mockResolvedValue(PRELOAD_ORDER),
  fetchBoard: vi.fn().mockResolvedValue(BOARD_MOCK),
}));

const routeState = vi.hoisted(() => ({ obj: null as unknown as { query: Record<string, string> } }));
const pushSpy = vi.hoisted(() => vi.fn());
vi.mock("vue-router", async () => {
  const { reactive } = await import("vue");
  routeState.obj = reactive({ query: {} as Record<string, string> });
  return {
    useRoute: () => routeState.obj,
    useRouter: () => ({ push: pushSpy }),
  };
});

import { fetchAdminOrder } from "../../api/orders";
import { createSettlement, fetchTodaySummary, voidSettlement } from "../../api/settlements";
import DeskView from "../DeskView.vue";

function mountView() {
  return mount(DeskView);
}

describe("DeskView 原型结构", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    routeState.obj.query = {};
    (createSettlement as ReturnType<typeof vi.fn>).mockResolvedValue({
      id: 555, order_id: 99, order_no: "R20261203-0099", amount: "4.44", method: "wechat_transfer",
    });
    (voidSettlement as ReturnType<typeof vi.fn>).mockResolvedValue({
      settlement_id: 555, voided_at: "2026-12-24T15:00:00", order_id: 99, order_status: "cancelled", amount: "4.44",
    });
    (fetchTodaySummary as ReturnType<typeof vi.fn>).mockResolvedValue({ count: 3, total: "261.00" });
    (fetchAdminOrder as ReturnType<typeof vi.fn>).mockResolvedValue(PRELOAD_ORDER);
  });

  it("renders category tree, weigh column, bill and today summary per prototype", async () => {
    const wrapper = mountView();
    await flushPromises();
    const text = wrapper.text();
    expect(wrapper.find(".d-title").exists()).toBe(false);
    expect(text).toContain("纸类");
    expect(text).toContain("纸板");
    expect(text).toContain("¥0.80/kg");
    expect(text).toContain("本单明细");
    expect(text).toContain("还没有明细");
    expect(text).toContain("结算方式");
    expect(text).toContain("微信转账");
    expect(text).toContain("现金");
    expect(text).toContain("已付");
    expect(text).toContain("261.00");
  });

  it("adds a weighed line with server-style half-up amount and pays", async () => {
    const wrapper = mountView();
    await flushPromises();
    const qtyInput = wrapper.find(".big-input");
    await qtyInput.setValue("5.55");
    expect(wrapper.text()).toContain("4.44"); // 0.80×5.55 行金额
    const addBtn = wrapper.findAll("button").find((b) => b.text() === "加入明细");
    await addBtn!.trigger("click");
    expect(wrapper.text()).toContain("纸板");
    expect(wrapper.text()).toContain("合计");

    const payBtn = wrapper.findAll("button").find((b) => b.text() === "确认付款");
    await payBtn!.trigger("click");
    await flushPromises();
    expect(createSettlement).toHaveBeenCalledWith(
      expect.objectContaining({
        order_id: null,
        items: [{ category_id: 1, weight: "5.55" }], // 未手改单价不带 override，服务端取称重日价
        method: "wechat_transfer",
      }),
    );
    const firstKey = (createSettlement as ReturnType<typeof vi.fn>).mock.calls[0][0]
      .idempotency_key as string;
    expect(firstKey).toMatch(/^[0-9a-f-]{36}$/);
    // 已入账盒
    expect(wrapper.text()).toContain("已入账");
    expect(wrapper.text()).toContain("R20261203-0099");
    expect(fetchTodaySummary).toHaveBeenCalledTimes(2); // 初始 + 入账后刷新

    // 再开一单重置
    const again = wrapper.findAll("button").find((b) => b.text() === "再开一单");
    await again!.trigger("click");
    expect(wrapper.text()).toContain("还没有明细");
  });

  it("rejects fractional quantity for unit-priced category", async () => {
    const wrapper = mountView();
    await flushPromises();
    const cat = wrapper.findAll(".cat-item").find((c) => c.text().includes("旧空调"));
    await cat!.trigger("click");
    await wrapper.find(".big-input").setValue("1.5");
    const addBtn = wrapper.findAll("button").find((b) => b.text() === "加入明细");
    await addBtn!.trigger("click");
    expect(wrapper.text()).toContain("数量需为整数");
    expect(wrapper.text()).toContain("还没有明细");
  });

  it("uses overridden unit price in amount and payload", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".price-input").setValue("0.75");
    await wrapper.find(".big-input").setValue("4");
    expect(wrapper.text()).toContain("3.00");
    const addBtn = wrapper.findAll("button").find((b) => b.text() === "加入明细");
    await addBtn!.trigger("click");
    const payBtn = wrapper.findAll("button").find((b) => b.text() === "确认付款");
    await payBtn!.trigger("click");
    await flushPromises();
    expect(createSettlement).toHaveBeenCalledWith(
      expect.objectContaining({
        order_id: null,
        items: [{ category_id: 1, weight: "4", unit_price: "0.75" }],
        method: "wechat_transfer",
      }),
    );
  });

  it("preloads an accepted order from ?order= priced at today's list, pays without override", async () => {
    routeState.obj.query = { order: "12" };
    const wrapper = mountView();
    await flushPromises();
    expect(fetchAdminOrder).toHaveBeenCalledWith(12);
    const text = wrapper.text();
    expect(text).toContain("R20261203-0012");
    expect(text).toContain("旧空调");
    expect(text).not.toContain("140.00"); // 快照昨价不得入账（称重日价）
    expect(text).toContain("150.00");

    const payBtn = wrapper.findAll("button").find((b) => b.text() === "确认付款");
    await payBtn!.trigger("click");
    await flushPromises();
    expect(createSettlement).toHaveBeenCalledWith(
      expect.objectContaining({
        order_id: 12,
        items: [{ category_id: 2, quantity: 1 }], // 未手改不带 unit_price，服务端按今日价目
        method: "wechat_transfer",
      }),
    );
  });

  it("blocks payment when the ?order= preload fails instead of degrading to walk-in", async () => {
    routeState.obj.query = { order: "12" };
    (fetchAdminOrder as ReturnType<typeof vi.fn>).mockRejectedValue(new Error("boom"));
    const wrapper = mountView();
    await flushPromises();
    expect(wrapper.text()).toContain("订单加载失败");

    // 加一行明细后收款仍被拦截：不得静默开散客单
    await wrapper.find(".big-input").setValue("2");
    const addBtn = wrapper.findAll("button").find((b) => b.text() === "加入明细");
    await addBtn!.trigger("click");
    const payBtn = wrapper.findAll("button").find((b) => b.text() === "确认付款");
    await payBtn!.trigger("click");
    await flushPromises();
    expect(createSettlement).not.toHaveBeenCalled();
  });

  it("summary failure does not block order preload", async () => {
    routeState.obj.query = { order: "12" };
    (fetchTodaySummary as ReturnType<typeof vi.fn>).mockRejectedValue(new Error("boom"));
    const wrapper = mountView();
    await flushPromises();
    expect(wrapper.text()).toContain("R20261203-0012");
    expect(wrapper.text()).not.toContain("加载失败，请刷新重试");
  });

  it("reloads the target order when the route query changes", async () => {
    const wrapper = mountView();
    await flushPromises();
    expect(wrapper.text()).toContain("还没有明细");
    routeState.obj.query = { order: "12" };
    await flushPromises();
    expect(fetchAdminOrder).toHaveBeenCalledWith(12);
    expect(wrapper.text()).toContain("R20261203-0012");
  });

  it("同品类重复加入弹出累加/覆盖选择，选「覆盖改重」后替换原行", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".big-input").setValue("5.55");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    await wrapper.find(".big-input").setValue("2");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    expect(wrapper.find(".dup-bar").exists()).toBe(true); // 先给选择，不直接静默覆盖
    expect(wrapper.find(".bill-row").text()).toContain("5.55");
    await wrapper.find(".dup-overwrite-btn").trigger("click");
    expect(wrapper.find(".dup-bar").exists()).toBe(false);
    expect(wrapper.findAll(".bill-row").length).toBe(1);
    expect(wrapper.text()).toContain("1.60"); // 0.80×2 覆盖旧行

    const payBtn = wrapper.findAll("button").find((b) => b.text() === "确认付款");
    await payBtn!.trigger("click");
    await flushPromises();
    expect(createSettlement).toHaveBeenCalledWith(
      expect.objectContaining({
        order_id: null,
        items: [{ category_id: 1, weight: "2" }],
        method: "wechat_transfer",
      }),
    );
  });

  it("reuses the same idempotency key when a failed payment is retried, rotates after 再开一单", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".big-input").setValue("2");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");

    (createSettlement as ReturnType<typeof vi.fn>).mockRejectedValueOnce(new Error("network"));
    let payBtn = wrapper.findAll("button").find((b) => b.text() === "确认付款");
    await payBtn!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("结算结果未明");

    // 账单未清空：重试必须复用同键（服务端幂等重放），不得换新键重复入账
    (createSettlement as ReturnType<typeof vi.fn>).mockResolvedValue({
      order_id: 99, order_no: "R20261203-0099", amount: "1.60", method: "wechat_transfer",
    });
    payBtn = wrapper.findAll("button").find((b) => b.text() === "确认付款");
    await payBtn!.trigger("click");
    await flushPromises();
    const calls = (createSettlement as ReturnType<typeof vi.fn>).mock.calls;
    expect(calls[1][0].idempotency_key).toBe(calls[0][0].idempotency_key);

    // 再开一单 = 新账单换新键
    await wrapper.findAll("button").find((b) => b.text() === "再开一单")!.trigger("click");
    await wrapper.find(".big-input").setValue("1");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    payBtn = wrapper.findAll("button").find((b) => b.text() === "确认付款");
    await payBtn!.trigger("click");
    await flushPromises();
    const calls2 = (createSettlement as ReturnType<typeof vi.fn>).mock.calls;
    expect(calls2[2][0].idempotency_key).not.toBe(calls2[0][0].idempotency_key);
  });

  it("locks the bill after an ambiguous failure: no edits, retry replays the identical payload", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".big-input").setValue("2");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    expect(wrapper.findAll(".bill-row").length).toBe(1);

    (createSettlement as ReturnType<typeof vi.fn>).mockRejectedValueOnce(new Error("network"));
    await wrapper.findAll("button").find((b) => b.text() === "确认付款")!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("账单已锁定");

    // 锁定态：加明细 / 删行 / 换品类都被拦截，账单保持原样
    await wrapper.find(".big-input").setValue("9");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    await wrapper.findAll("button").find((b) => b.text() === "×")!.trigger("click");
    const ac = wrapper.findAll(".cat-item").find((c) => c.text().includes("旧空调"));
    await ac!.trigger("click");
    expect(wrapper.findAll(".bill-row").length).toBe(1);
    expect(wrapper.text()).toContain("纸板");

    // 原样重试：payload 与首请求逐字段相同（同键安全重放）
    (createSettlement as ReturnType<typeof vi.fn>).mockResolvedValue({
      order_id: 99, order_no: "R20261203-0099", amount: "1.60", method: "wechat_transfer",
    });
    await wrapper.findAll("button").find((b) => b.text() === "确认付款")!.trigger("click");
    await flushPromises();
    const calls = (createSettlement as ReturnType<typeof vi.fn>).mock.calls;
    expect(calls[1][0]).toEqual(calls[0][0]);
    expect(wrapper.text()).toContain("已入账");

    // 再开一单后恢复可编辑
    await wrapper.findAll("button").find((b) => b.text() === "再开一单")!.trigger("click");
    await wrapper.find(".big-input").setValue("1");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    expect(wrapper.findAll(".bill-row").length).toBe(1);
  });

  it("keeps the bill editable when the server returns a definite 4xx error", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".big-input").setValue("2");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");

    (createSettlement as ReturnType<typeof vi.fn>).mockRejectedValueOnce({
      response: { data: { detail: "合计金额超出可受理范围" } },
    });
    await wrapper.findAll("button").find((b) => b.text() === "确认付款")!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("合计金额超出可受理范围");
    expect(wrapper.text()).not.toContain("账单已锁定"); // 服务端已有结论，允许改单

    await wrapper.find(".big-input").setValue("1");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    expect(wrapper.text()).toContain("0.80"); // 0.80×1 覆盖旧行
  });

  it("rejects an overridden price with more than two decimals", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".price-input").setValue("0.755");
    await wrapper.find(".big-input").setValue("10");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    expect(wrapper.text()).toContain("单价最多两位小数");
    expect(wrapper.text()).toContain("还没有明细");
  });

  it("filters categories by search box and shows empty hint on miss", async () => {
    const wrapper = mountView();
    await flushPromises();
    const search = wrapper.find(".cat-search");
    await search.setValue("旧空调");
    expect(wrapper.findAll(".cat-item").length).toBe(1);
    expect(wrapper.text()).toContain("家电");

    await search.setValue("不存在的货");
    expect(wrapper.findAll(".cat-item").length).toBe(0);
    expect(wrapper.text()).toContain("无匹配品类");

    // 锁单时仍可搜索（只禁选品）
    (createSettlement as ReturnType<typeof vi.fn>).mockRejectedValueOnce(new Error("network"));
    await wrapper.find(".big-input").setValue("2");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    await wrapper.findAll("button").find((b) => b.text() === "确认付款")!.trigger("click");
    await flushPromises();
    await search.setValue("纸板");
    expect(wrapper.findAll(".cat-item").length).toBe(1);
    expect((wrapper.find(".cat-item").element as HTMLButtonElement).disabled).toBe(true);
  });

  it("focuses weight input on category pick and adds line via Enter", async () => {
    const wrapper = mount(DeskView, { attachTo: document.body });
    await flushPromises();
    const acBtn = wrapper.findAll(".cat-item").find((b) => b.text().includes("旧空调"))!;
    await acBtn.trigger("click");
    await flushPromises();
    const qtyEl = wrapper.find(".big-input").element as HTMLInputElement;
    expect(document.activeElement).toBe(qtyEl);

    await wrapper.find(".big-input").setValue("2");
    await wrapper.find(".big-input").trigger("keydown.enter");
    expect(wrapper.text()).toContain("300.00");
    expect((wrapper.find(".big-input").element as HTMLInputElement).value).toBe("");
    expect(document.activeElement).toBe(qtyEl);
    wrapper.unmount();
  });

  it("loads a bill line back into weigh column on click, but ignores clicks when locked", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".price-input").setValue("0.70");
    await wrapper.find(".big-input").setValue("5.5");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");

    // 先切到别的品类，再点明细行回填
    await wrapper.findAll(".cat-item").find((b) => b.text().includes("旧空调"))!.trigger("click");
    expect((wrapper.find(".big-input").element as HTMLInputElement).value).toBe("");

    await wrapper.find(".bill-edit").trigger("click");
    await flushPromises();
    expect((wrapper.find(".big-input").element as HTMLInputElement).value).toBe("5.5");
    expect((wrapper.find(".price-input").element as HTMLInputElement).value).toBe("0.70");
    expect(wrapper.find(".sel-title").text()).toBe("纸板");
    expect(wrapper.find(".sel-badge").text()).toContain("按重计");

    // 锁单后点明细行不回填
    (createSettlement as ReturnType<typeof vi.fn>).mockRejectedValueOnce(new Error("network"));
    await wrapper.findAll("button").find((b) => b.text() === "确认付款")!.trigger("click");
    await flushPromises();
    await wrapper.find(".big-input").setValue("1");
    await wrapper.find(".bill-edit").trigger("click");
    expect((wrapper.find(".big-input").element as HTMLInputElement).value).toBe("1");
  });

  it("blocks bill edits while payment request is still in flight (0.18.0 三镜 high)", async () => {
    let rejectPay!: (e: unknown) => void;
    (createSettlement as ReturnType<typeof vi.fn>).mockReturnValueOnce(
      new Promise((_, rej) => { rejectPay = rej; }),
    );
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".big-input").setValue("2");
    await wrapper.find(".big-input").trigger("keydown.enter");

    await wrapper.findAll("button").find((b) => b.text() === "确认付款")!.trigger("click");
    // 慢请求在途：明细回填、删行、切品类、改结算方式均须冻结
    await wrapper.find(".bill-edit").trigger("click");
    await wrapper.findAll(".cat-item").find((b) => b.text().includes("旧空调"))!.trigger("click");
    await wrapper.findAll(".radio-item").find((r) => r.text().includes("现金"))!.trigger("click");
    await wrapper.find(".big-input").setValue("9");
    await wrapper.find(".big-input").trigger("keydown.enter");
    expect((wrapper.find(".bill-edit").element as HTMLButtonElement).disabled).toBe(true);
    expect((wrapper.find(".cat-item").element as HTMLButtonElement).disabled).toBe(true);
    expect(wrapper.text()).toContain("¥ 1.60");
    expect(wrapper.text()).toContain("2kg × ¥0.80");

    rejectPay(new Error("network"));
    await flushPromises();
    expect(wrapper.text()).toContain("账单已锁定");
    await wrapper.findAll("button").find((b) => b.text() === "确认付款")!.trigger("click");
    await flushPromises();
    const calls = (createSettlement as ReturnType<typeof vi.fn>).mock.calls;
    expect(calls[1][0]).toEqual(calls[0][0]);
  });

  it("treats FastAPI 422 array detail as a correctable validation error, not a lock", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".big-input").setValue("2");
    await wrapper.find(".big-input").trigger("keydown.enter");
    (createSettlement as ReturnType<typeof vi.fn>).mockRejectedValueOnce({
      response: { status: 422, data: { detail: [{ msg: "Input should be less than or equal to 10000" }] } },
    });
    await wrapper.findAll("button").find((b) => b.text() === "确认付款")!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("输入校验未通过");
    expect(wrapper.text()).not.toContain("账单已锁定");
    expect((wrapper.find(".bill-edit").element as HTMLButtonElement).disabled).toBe(false);
    await wrapper.find(".bill-edit").trigger("click");
    await wrapper.find(".big-input").setValue("1");
    await wrapper.find(".big-input").trigger("keydown.enter");
    expect(wrapper.text()).toContain("1kg × ¥0.80");
  });

  it("keeps snapshot unit_price override for unpriced preloaded category across repeated corrections", async () => {
    routeState.obj.query = { order: "12" };
    (fetchAdminOrder as ReturnType<typeof vi.fn>).mockResolvedValue({
      ...PRELOAD_ORDER,
      items: [{ category_id: 9, category_name: "旧风扇", pricing_type: "weight", weight: "2.00", quantity: null, unit_price: "3.50", amount: "7.00", unit: "kg" }],
    });
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".bill-edit").trigger("click");
    await wrapper.find(".big-input").setValue("4");
    await wrapper.find(".big-input").trigger("keydown.enter");
    // 入行后 priceEdit 被清空，再次直接改重量入行仍须携带快照单价
    await wrapper.find(".big-input").setValue("5");
    await wrapper.find(".big-input").trigger("keydown.enter");
    await wrapper.find(".dup-overwrite-btn").trigger("click");
    await wrapper.findAll("button").find((b) => b.text() === "确认付款")!.trigger("click");
    await flushPromises();
    expect(createSettlement).toHaveBeenCalledWith(
      expect.objectContaining({
        order_id: 12,
        items: [{ category_id: 9, weight: "5", unit_price: "3.50" }],
      }),
    );
  });

  it("uses text inputs with inputmode=decimal (no native number/search spinners) and unit label from category", async () => {
    const wrapper = mountView();
    await flushPromises();
    expect(wrapper.find('input[type="number"]').exists()).toBe(false);
    expect(wrapper.find('input[type="search"]').exists()).toBe(false);
    expect(wrapper.find('select').exists()).toBe(false);
    expect((wrapper.find(".big-input").element as HTMLInputElement).type).toBe("text");
    expect(wrapper.find(".big-input").attributes("inputmode")).toBe("decimal");
    expect((wrapper.find(".price-input").element as HTMLInputElement).type).toBe("text");

    await wrapper.findAll(".cat-item").find((b) => b.text().includes("旧空调"))!.trigger("click");
    expect(wrapper.find(".big-unit").text()).toBe("台");
  });

  it("stepper buttons ±0.5 / ±1 adjust quantity without native spinner", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text() === "+0.5")!.trigger("click");
    expect((wrapper.find(".big-input").element as HTMLInputElement).value).toBe("0.50");
    await wrapper.findAll("button").find((b) => b.text() === "+0.5")!.trigger("click");
    expect((wrapper.find(".big-input").element as HTMLInputElement).value).toBe("1.00");

    await wrapper.findAll(".cat-item").find((b) => b.text().includes("旧空调"))!.trigger("click");
    await wrapper.findAll("button").find((b) => b.text() === "+1")!.trigger("click");
    expect((wrapper.find(".big-input").element as HTMLInputElement).value).toBe("1");
  });

  it("applies 抹零 quick chips and custom discount + remark, shows 原价/优惠/实付 and sends discount_amount", async () => {
    const wrapper = mountView();
    await flushPromises();
    // 16.32 = 0.80 * 20.40
    await wrapper.find(".big-input").setValue("20.4");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    expect(wrapper.text()).toContain("16.32");

    await wrapper.findAll("button").find((b) => b.text() === "抹到整元")!.trigger("click");
    expect((wrapper.find(".discount-input").element as HTMLInputElement).value).toBe("0.32");
    expect(wrapper.text()).toContain("16.00"); // 实付抹零后

    // 非法字符与超长小数被输入过滤即时拦截，无法形成非法抹零
    await wrapper.find(".discount-input").setValue("abc");
    expect((wrapper.find(".discount-input").element as HTMLInputElement).value).toBe("");
    await wrapper.find(".discount-input").setValue("37.019999999999996");
    expect((wrapper.find(".discount-input").element as HTMLInputElement).value).toBe("37.01");

    await wrapper.find(".discount-input").setValue("0.32");
    await wrapper.find(".remark-input").setValue("老顾客抹零");
    await wrapper.findAll("button").find((b) => b.text() === "确认付款")!.trigger("click");
    await flushPromises();
    expect(createSettlement).toHaveBeenCalledWith(
      expect.objectContaining({
        discount_amount: "0.32",
        remark: "老顾客抹零",
      }),
    );
    expect(wrapper.text()).toContain("已付款给居民");
    // 再开一单清空抹零与备注
    await wrapper.findAll("button").find((b) => b.text() === "再开一单")!.trigger("click");
    expect((wrapper.find(".discount-input").element as HTMLInputElement).value).toBe("");
  });

  it("shows preloaded customer phone/code/remark/address with copy and links pending orders via custom dropdown", async () => {
    routeState.obj.query = { order: "12" };
    const wrapper = mountView();
    await flushPromises();
    const text = wrapper.text();
    expect(text).toContain("赵师傅");
    expect(text).toContain("139 1234 5678");
    expect(text).toContain("668899");
    expect(text).toContain("冰箱后面还有一台旧风扇一起带走");
    expect(text).toContain("梧桐里 12 号 301");
    expect(text).toContain("赊账挂账"); // 刀 5 开放赊账支付

    // 台内自绘下拉选关联待办单
    await wrapper.find(".order-pick-btn").trigger("click");
    const opts = wrapper.findAll('[role="option"]');
    expect(opts.length).toBeGreaterThanOrEqual(1);
    await opts.find((o) => o.text().includes("R20261203-0031") || o.text().includes("…0031"))!.trigger("click");
    expect(pushSpy).toHaveBeenCalledWith({ path: "/desk", query: { order: "31" } });
  });

  it("renders desktop two-zone workstation with side-by-side weigh/customer and split bill/pay panel", async () => {
    const wrapper = mountView();
    await flushPromises();
    expect(wrapper.find(".desk-page > .desk-workspace.cols").exists()).toBe(true);
    expect(wrapper.find(".desk-workspace > .cat-col .cat-list-wrap").exists()).toBe(true);
    expect(wrapper.find(".desk-side > .desk-side-top > .weigh-col").exists()).toBe(true);
    expect(wrapper.find(".desk-side-top > .cust-card").exists()).toBe(true);
    expect(wrapper.find(".desk-side > .bill-card .bill-main-grid .bill-list-wrap").exists()).toBe(true);
    expect(wrapper.find(".bill-main-grid .bill-pay-panel .pay-btn").exists()).toBe(true);
    expect(wrapper.find(".desk-mobile").exists()).toBe(false);
  });

  it("renders mobile single-flow layout with collapsible bill drawer and single pay button", async () => {
    const origMatchMedia = window.matchMedia;
    window.matchMedia = ((q: string) => ({
      matches: q.includes("max-width: 768px"), media: q, onchange: null,
      addListener: () => {}, removeListener: () => {},
      addEventListener: () => {}, removeEventListener: () => {}, dispatchEvent: () => false,
    })) as unknown as typeof window.matchMedia;
    try {
      const wrapper = mountView();
      await flushPromises();
      expect(wrapper.find(".desk-mobile").exists()).toBe(true);
      expect(wrapper.find(".cat-col").exists()).toBe(false);
      await wrapper.find(".big-input").setValue("2");
      await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");

      // 明细抽屉展开
      await wrapper.find(".mob-bill-toggle").trigger("click");
      expect(wrapper.find(".mob-bill-sheet").exists()).toBe(true);
      const payBtns = wrapper.findAll("button").filter((b) => b.text() === "确认付款");
      expect(payBtns.length).toBe(1);
      await payBtns[0].trigger("click");
      await flushPromises();
      expect(createSettlement).toHaveBeenCalledTimes(1);
      wrapper.unmount();
    } finally {
      window.matchMedia = origMatchMedia;
    }
  });

  it("formats discount on blur: integer gets two decimals, empty stays empty", async () => {
    const wrapper = mountView();
    await flushPromises();
    const input = wrapper.find(".discount-input");
    await input.setValue("5");
    await input.trigger("blur");
    expect((wrapper.find(".discount-input").element as HTMLInputElement).value).toBe("5.00");

    await wrapper.find(".discount-input").setValue("");
    await wrapper.find(".discount-input").trigger("blur");
    expect((wrapper.find(".discount-input").element as HTMLInputElement).value).toBe("");
  });

  it("hides the 抹零优惠 total row when discount is zero", async () => {
    const wrapper = mountView();
    await flushPromises();
    expect(wrapper.find(".tb-row.disc").exists()).toBe(false);
    await wrapper.find(".big-input").setValue("2");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    expect(wrapper.find(".tb-row.disc").exists()).toBe(false); // 零优惠不占行

    await wrapper.find(".discount-input").setValue("0.5");
    expect(wrapper.find(".tb-row.disc").exists()).toBe(true);
  });

  it("toggles 议价说明 chips with a selected highlight and no duplicates", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".big-input").setValue("2");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");

    const chip = () => wrapper.findAll(".remark-chip").find((c) => c.text() === "杂质偏多")!;
    await chip().trigger("click");
    expect((wrapper.find(".remark-input").element as HTMLInputElement).value).toBe("杂质偏多");
    expect(chip().classes()).toContain("chip-on");

    await chip().trigger("click"); // 再点同一原因取消
    expect((wrapper.find(".remark-input").element as HTMLInputElement).value).toBe("");
    expect(chip().classes()).not.toContain("chip-on");

    await chip().trigger("click");
    await wrapper.findAll(".remark-chip").find((c) => c.text() === "老主顾价")!.trigger("click");
    expect((wrapper.find(".remark-input").element as HTMLInputElement).value).toBe("杂质偏多 老主顾价");
  });

  it("drops the duplicate topbar chip and switches subtitle/guide by mode", async () => {
    const wrapper = mountView();
    await flushPromises();
    // 右上「今日已付」胶囊已移除，今日摘要提至顶栏副标（对齐 Golden a5）
    expect(wrapper.find(".desk-summary-chip").exists()).toBe(false);
    expect(wrapper.find(".weigh-col .add-btn").exists()).toBe(true);
    expect(wrapper.text()).toContain("今日已结");
    expect(wrapper.text()).toContain("已付 ¥");

    await wrapper.findAll(".mode-btn").find((b) => b.text() === "混装一口价")!.trigger("click");
    expect(wrapper.text()).toContain("整包一口价收购 · 库存页拆包");
    expect(wrapper.text()).not.toContain("今日价 ·");
    expect(wrapper.text()).toContain("确认付款");
    // 未输入时右栏不渲染假明细行与假参考均价
    expect(wrapper.text()).toContain("输入总重与一口价后自动计算明细与参考均价");
    expect(wrapper.text()).not.toContain("混装统货（待分拣）");
    expect(wrapper.find(".ref-price-bar").exists()).toBe(false);

    await wrapper.find('input[aria-label="混装总重量"]').setValue("20");
    await wrapper.find('input[aria-label="混装一口价金额"]').setValue("66.66");
    expect(wrapper.text()).toContain("混装统货（待分拣）");
    expect(wrapper.text()).toContain("3.33"); // 66.66/20 参考均价
    expect(wrapper.find(".ref-price-bar").exists()).toBe(true);
    // 混装模式同样保留右下今日摘要
    expect(wrapper.find(".summary").exists()).toBe(true);
  });

  it("mobile: flattens category picker to search/group chips/price band and shows walk-in card above pay bar", async () => {
    const origMatchMedia = window.matchMedia;
    window.matchMedia = ((q: string) => ({
      matches: q.includes("max-width: 768px"), media: q, onchange: null,
      addListener: () => {}, removeListener: () => {},
      addEventListener: () => {}, removeEventListener: () => {}, dispatchEvent: () => false,
    })) as unknown as typeof window.matchMedia;
    try {
      const wrapper = mountView();
      await flushPromises();
      // 重复的「12 个常用品类网格」层已去掉，横滑带价为两位小数
      expect(wrapper.find(".mob-all-cats").exists()).toBe(false);
      const chips = wrapper.findAll(".mob-cat-chip");
      expect(chips.length).toBe(2); // 全部品类（不止常用品类）都在横滑带
      expect(chips[0].text()).toContain("纸板 ¥0.80");
      // 客户信息卡不再藏在明细抽屉底部
      expect(wrapper.find(".mob-cust-edit").exists()).toBe(true);
      expect(wrapper.find(".mob-bill-sheet").exists()).toBe(false);
      // 赊账选中时提示必须填手机号（结算方式在明细抽屉内，先展开）
      await wrapper.find(".mob-bill-toggle").trigger("click");
      await wrapper.findAll(".radio-item").find((r) => r.text().includes("赊账挂账"))!.trigger("click");
      expect(wrapper.text()).toContain("赊账需填写客户手机号");
      wrapper.unmount();
    } finally {
      window.matchMedia = origMatchMedia;
    }
  });
});


describe("DeskView 0.27.0 防呆与红冲", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    routeState.obj.query = {};
    (createSettlement as ReturnType<typeof vi.fn>).mockResolvedValue({
      id: 555, order_id: 99, order_no: "R20261203-0099", amount: "4.44", method: "wechat_transfer",
    });
    (voidSettlement as ReturnType<typeof vi.fn>).mockResolvedValue({
      settlement_id: 555, voided_at: "2026-12-24T15:00:00", order_id: 99, order_status: "cancelled", amount: "4.44",
    });
    (fetchAdminOrder as ReturnType<typeof vi.fn>).mockResolvedValue(PRELOAD_ORDER);
  });

  it("同品类支持累加、取消提示，以及明细回填编辑直接更新不弹提示", async () => {
    const wrapper = mountView();
    await flushPromises();
    const addBtn = () => wrapper.findAll("button").find((b) => b.text() === "加入明细")!;
    await wrapper.find(".big-input").setValue("5.55");
    await addBtn().trigger("click");
    await wrapper.find(".big-input").setValue("2");
    await addBtn().trigger("click");
    expect(wrapper.find(".dup-bar").exists()).toBe(true);
    expect(wrapper.find(".dup-sum-btn").text()).toContain("7.55");

    await wrapper.find(".dup-sum-btn").trigger("click");
    expect(wrapper.findAll(".bill-row").length).toBe(1);
    expect(wrapper.find(".bill-row").text()).toContain("7.55kg");
    expect(wrapper.find(".bill-row").text()).toContain("6.04");

    await wrapper.find(".big-input").setValue("1");
    await addBtn().trigger("click");
    expect(wrapper.find(".dup-bar").exists()).toBe(true);
    await wrapper.find(".dup-cancel").trigger("click");
    expect(wrapper.find(".dup-bar").exists()).toBe(false);
    expect(wrapper.find(".bill-row").text()).toContain("7.55kg");

    await wrapper.find(".bill-edit").trigger("click");
    await wrapper.find(".big-input").setValue("8");
    await addBtn().trigger("click");
    expect(wrapper.find(".dup-bar").exists()).toBe(false);
    expect(wrapper.findAll(".bill-row").length).toBe(1);
    expect(wrapper.find(".bill-row").text()).toContain("8kg");
    expect(wrapper.find(".bill-row").text()).toContain("6.40");
  });

  it("收款回执可原地红冲作废（原因校验 + 调接口 + 重置称重台）", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".big-input").setValue("5.55");
    await wrapper.findAll("button").find((b) => b.text() === "加入明细")!.trigger("click");
    await wrapper.findAll("button").find((b) => b.text() === "确认付款")!.trigger("click");
    await flushPromises();
    expect(wrapper.find(".paid-box").exists()).toBe(true);

    await wrapper.find(".void-open-btn").trigger("click");
    expect(wrapper.find(".void-panel").exists()).toBe(true);
    await wrapper.find(".void-confirm-btn").trigger("click");
    expect(voidSettlement).not.toHaveBeenCalled();
    expect(wrapper.find(".void-panel").text()).toContain("请填写红冲原因");

    await wrapper.find(".void-chip").trigger("click");
    await wrapper.find(".void-confirm-btn").trigger("click");
    await flushPromises();
    expect(voidSettlement).toHaveBeenCalledWith(555, "称错重");
    expect(wrapper.find(".paid-box").exists()).toBe(false);
    expect(wrapper.text()).toContain("还没有明细");
    expect(wrapper.find(".void-done-tip").text()).toContain("已红冲");
  });

  it("免估重看货单预载：未填重量的按重项不进明细，提示待实称", async () => {
    routeState.obj.query = { order: "12" };
    (fetchAdminOrder as ReturnType<typeof vi.fn>).mockResolvedValue({
      ...PRELOAD_ORDER,
      estimate_pending: true,
      items: [
        { category_id: 1, category_name: "纸板", pricing_type: "weight", weight: null, quantity: null, unit_price: "0.80", amount: "0.00", unit: "kg" },
        PRELOAD_ORDER.items[0],
      ],
    });
    const wrapper = mountView();
    await flushPromises();
    expect(wrapper.findAll(".bill-row").length).toBe(1);
    expect(wrapper.find(".bill-row").text()).toContain("旧空调");
    expect(wrapper.text()).toContain("待实称");
    expect(wrapper.text()).toContain("纸板");
  });
});
