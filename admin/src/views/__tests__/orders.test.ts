import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

const BOARD = vi.hoisted(() => ({
  pending: [
    {
      id: 11, order_no: "R20261203-0011", type: "pickup", status: "pending",
      time_slot: "14:00–17:00", slot_date: "2026-12-30", address: "翠湖苑 3 栋 502",
      created_at: "2026-12-03T09:00:00", summary: "纸板 15kg", total_estimated: "18.00",
      settled_amount: null, verify_code: "826419",
      contact_name: "王女士", contact_phone: "13857128890", remark: "纸箱已捆好放一楼门口",
      items: [{ category_id: 1, category_name: "纸板", pricing_type: "weight", weight: "15.00", quantity: null, unit_price: "1.20", amount: "18.00", unit: "kg" }],
    },
    {
      id: 15, order_no: "R20261203-0015", type: "pickup", status: "pending",
      time_slot: "09:00–12:00", slot_date: "2020-01-01", address: "老城街 1 号",
      created_at: "2026-12-02T08:00:00", summary: "废铁 10kg", total_estimated: "20.00",
      settled_amount: null, verify_code: "409218",
      contact_name: "", contact_phone: "13900001111", remark: "",
      items: [{ category_id: 2, category_name: "废铁", pricing_type: "weight", weight: "10.00", quantity: null, unit_price: "2.00", amount: "20.00", unit: "kg" }],
    },
  ],
  accepted: [
    {
      id: 12, order_no: "R20261203-0012", type: "pickup", status: "accepted",
      time_slot: "14:00–17:00", slot_date: "2026-12-30", address: "梧桐里 12 号 301",
      created_at: "2026-12-03T08:00:00", summary: "旧空调 ×1台", total_estimated: "150.00",
      settled_amount: null, verify_code: "302177",
      contact_name: "", contact_phone: "18602715520", remark: "",
      items: [{ category_id: 2, category_name: "旧空调", pricing_type: "unit", weight: null, quantity: 1, unit_price: "150.00", amount: "150.00", unit: "台" }],
    },
  ],
  done_today: [
    {
      id: 13, order_no: "R20261203-0013", type: "dropoff", status: "done",
      time_slot: null, slot_date: null, address: null,
      created_at: "2026-12-03T07:30:00", settled_at: "2026-12-03T13:12:00",
      summary: "杂塑 5.5kg", total_estimated: "12.40", settled_amount: "12.08",
      settle_method: "wechat_transfer", discount_amount: "0.32", settlement_id: 77,
      verify_code: null, contact_name: "", contact_phone: "13800138890", remark: "",
      items: [{ category_id: 3, category_name: "杂塑", pricing_type: "weight", weight: "5.50", quantity: null, unit_price: "2.25", amount: "12.40", unit: "kg" }],
    },
  ],
  today_settled_count: 1,
  today_settled_total: "12.08",
}));

const HISTORY = vi.hoisted(() => ({
  items: [
    {
      id: 21, order_no: "CX202612230128", type: "pickup", status: "done",
      time_slot: "14:00–17:00", slot_date: "2026-12-23", address: "阳光花园 3栋",
      created_at: "2026-12-23T09:00:00", summary: "纸板 20kg", total_estimated: "16.00",
      settled_amount: "15.20", settle_method: "cash", discount_amount: "0.80",
      verify_code: "111222", contact_name: "陈先生", contact_phone: "13907158821", remark: "老客户",
      items: [{ category_id: 1, category_name: "纸板", pricing_type: "weight", weight: "20", quantity: null, unit_price: "0.8", amount: "15.2", unit: "kg" }],
    },
    {
      id: 22, order_no: "R20261220-0022", type: "dropoff", status: "cancelled",
      time_slot: null, slot_date: null, address: null,
      created_at: "2026-12-20T10:00:00", summary: "杂塑 3kg", total_estimated: "6.00",
      settled_amount: null, settle_method: null, discount_amount: null,
      verify_code: null, contact_name: "", contact_phone: "", remark: "",
      items: [{ category_id: 3, category_name: "杂塑", pricing_type: "weight", weight: "3.00", quantity: null, unit_price: "2.00", amount: "6.00", unit: "kg" }],
    },
  ],
  total: 21, page: 1, page_size: 20,
}));

vi.mock("../../api/orders", () => ({
  fetchBoard: vi.fn().mockResolvedValue(BOARD),
  acceptOrder: vi.fn().mockResolvedValue({}),
  cancelOrder: vi.fn().mockResolvedValue({}),
  updateSlot: vi.fn().mockResolvedValue({}),
  fetchAdminOrders: vi.fn().mockResolvedValue(HISTORY),
  exportOrdersCsv: vi.fn().mockResolvedValue(new Blob(["csv"], { type: "text/csv" })),
}));

vi.mock("../../api/settlements", () => ({
  voidSettlement: vi.fn().mockResolvedValue({
    settlement_id: 77, voided_at: "2026-12-24T15:00:00", order_id: 13, order_status: "cancelled", amount: "12.08",
  }),
}));

const pushSpy = vi.hoisted(() => vi.fn());
vi.mock("vue-router", () => ({
  useRouter: () => ({ push: pushSpy }),
  useRoute: () => ({ query: {} }),
}));

import { acceptOrder, cancelOrder, exportOrdersCsv, fetchAdminOrders, fetchBoard, updateSlot } from "../../api/orders";
import OrdersView from "../OrdersView.vue";

function mountView() {
  return mount(OrdersView);
}

describe("OrdersView polish-v1 Golden 落地", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (fetchBoard as ReturnType<typeof vi.fn>).mockResolvedValue(BOARD);
    (fetchAdminOrders as ReturnType<typeof vi.fn>).mockResolvedValue(HISTORY);
  });

  it("renders stats, three columns, phone/code/remark, overdue badge sorted to top and 抹零 on done card", async () => {
    const wrapper = mountView();
    await flushPromises();
    const text = wrapper.text();
    expect(wrapper.find(".d-title").exists()).toBe(false);
    expect(text).toContain("今日已付给居民");
    expect(text).toContain("12.08");
    expect(text).toContain("已逾期");
    expect(text).toContain("138 5712 8890");
    expect(text).toContain("码 826419");
    expect(text).toContain("备注：纸箱已捆好放一楼门口");
    expect(text).toContain("抹零 ¥0.32");
    expect(text).not.toContain("预约 ");
    // 单号完整显示，无 R···0011 截断
    expect(text).toContain("R20261203-0011");
    expect(text).not.toContain("R…0011");
    // 逾期卡排在待接单列第一位
    const pendingCol = wrapper.findAll(".kcol")[0];
    const firstCard = pendingCol.findAll(".kcard")[0];
    expect(firstCard.classes()).toContain("overdue");
    expect(firstCard.text()).toContain("废铁 10kg");
  });

  it("filters board cards by phone or order number", async () => {
    const wrapper = mountView();
    await flushPromises();
    const input = wrapper.find('input[aria-label="搜索手机号或单号"]');
    await input.setValue("13857128890");
    const pendingCards = wrapper.findAll(".kcol")[0].findAll(".kcard");
    expect(pendingCards).toHaveLength(1);
    expect(pendingCards[0].text()).toContain("纸板 15kg");
  });

  it("shows current month in board header date note (no zero-based month bug)", async () => {
    const wrapper = mountView();
    await flushPromises();
    const now = new Date();
    expect(wrapper.text()).toContain(`${now.getMonth() + 1}月${now.getDate()}日 星期`);
  });

  it("copies phone number with confirmation feedback", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find('button[aria-label="复制手机号 13900001111"]').trigger("click");
    await flushPromises();
    expect(writeText).toHaveBeenCalledWith("13900001111");
    expect(wrapper.text()).toContain("已复制手机号");
  });

  it("falls back to execCommand copy when clipboard API rejects", async () => {
    const writeText = vi.fn().mockRejectedValue(new Error("denied"));
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    (document as unknown as { execCommand: (cmd: string) => boolean }).execCommand = vi.fn().mockReturnValue(true);
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find('button[aria-label="复制手机号 13900001111"]').trigger("click");
    await flushPromises();
    expect(document.execCommand).toHaveBeenCalledWith("copy");
    expect(wrapper.text()).toContain("已复制手机号");
  });

  it("accepts and cancels with confirm dialog warning about offline notice", async () => {
    const wrapper = mountView();
    await flushPromises();
    const acceptBtn = wrapper.findAll("button").find((b) => b.text() === "接单")!;
    await acceptBtn.trigger("click");
    await flushPromises();
    expect(acceptOrder).toHaveBeenCalledWith(15); // 逾期卡排第一
    expect(fetchBoard).toHaveBeenCalledTimes(2);

    const cancelBtn = wrapper.findAll("button").find((b) => b.text() === "取消")!;
    await cancelBtn.trigger("click");
    await flushPromises();
    expect(cancelOrder).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain("站长取消不会自动发送微信通知给客户");
    await wrapper.findAll("button").find((b) => b.text() === "确认取消")!.trigger("click");
    await flushPromises();
    expect(cancelOrder).toHaveBeenCalledWith(15);
  });

  it("改时间 opens custom dialog with date cards and keyboard listbox, never cycles legacy strings", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text() === "改时间")!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("修改预约时间");
    expect(wrapper.find('[role="listbox"]').exists()).toBe(true);
    expect(wrapper.text()).not.toContain("确认后同步更新看板，并触发微信进度通知"); // 刀5才发微信推送，不写假承诺

    // 选明天 + 键盘 ArrowDown 跳过不可选项
    const tomorrowBtn = wrapper.findAll(".q-day").find((b) => b.text().includes("明天"))!;
    await tomorrowBtn.trigger("click");
    const listbox = wrapper.find('[role="listbox"]');
    await listbox.trigger("keydown", { key: "ArrowDown" });
    await wrapper.findAll("button").find((b) => b.text() === "确认修改时间")!.trigger("click");
    await flushPromises();

    expect(updateSlot).toHaveBeenCalledTimes(1);
    const [id, slot, date] = (updateSlot as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(id).toBe(15);
    expect(["09:00–12:00", "14:00–17:00", "18:00–20:00"]).toContain(slot);
    expect(date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });

  it("去称重结算 jumps to desk with order preloaded", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text() === "去称重结算")!.trigger("click");
    expect(pushSpy).toHaveBeenCalledWith({ path: "/desk", query: { order: "12" } });
  });

  it("switches to 历史订单 tab, filters, expands detail and exports 表格", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll('[role="tab"]').find((t) => t.text() === "历史订单")!.trigger("click");
    await flushPromises();
    expect(fetchAdminOrders).toHaveBeenCalledWith(expect.objectContaining({ status: "all", page: 1 }));
    expect(wrapper.text()).toContain("CX202612230128");
    expect(wrapper.text()).toContain("¥15.20");
    expect(wrapper.text()).toContain("已抹零 ¥0.80");
    expect(wrapper.text()).toContain("共 21 条记录");

    await wrapper.findAll("button").find((b) => b.text() === "详情")!.trigger("click");
    expect(wrapper.find(".detail-tr").exists()).toBe(true);
    expect(wrapper.text()).toContain("阳光花园 3栋");

    await wrapper.find("button.export-btn").trigger("click");
    await flushPromises();
    expect(exportOrdersCsv).toHaveBeenCalledWith(expect.objectContaining({ status: "all" }));
  });

  it("历史表格对无联系人且无电话的订单合并显示一行「未留联系方式」", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll('[role="tab"]').find((t) => t.text() === "历史订单")!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("未留联系方式");
  });

  it("历史日期接入自绘 DatePicker：中文占位、8 位数字掩码与非法月日拦截", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll('[role="tab"]').find((t) => t.text() === "历史订单")!.trigger("click");
    await flushPromises();
    const callsAfterTab = (fetchAdminOrders as ReturnType<typeof vi.fn>).mock.calls.length;

    const from = wrapper.find('input[aria-label="开始日期"]');
    expect(from.attributes("placeholder")).toBe("开始日期");
    expect(wrapper.find('input[aria-label="结束日期"]').attributes("placeholder")).toBe("结束日期");
    await from.setValue("20261209");
    expect((from.element as HTMLInputElement).value).toBe("2026-12-09");
    // 已带 - 的输入保留分隔符位置
    await from.setValue("2026-12-09");
    expect((from.element as HTMLInputElement).value).toBe("2026-12-09");

    // 非法月日：掩码保留形状，查询被拦截且不发起请求
    await from.setValue("20261309");
    expect((from.element as HTMLInputElement).value).toBe("2026-13-09");
    await wrapper.findAll("button").find((b) => b.text() === "查询")!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("开始日期请填完整的年月日");
    expect((fetchAdminOrders as ReturnType<typeof vi.fn>).mock.calls.length).toBe(callsAfterTab);
  });

  it("改期弹窗快捷日期高亮只由日期比较得出：其他日期输入后高亮自动取消", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text() === "改时间")!.trigger("click");
    await flushPromises();
    const isoOf = (d: Date) =>
      `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    const quick = () => wrapper.findAll(".q-day");
    // 逾期单（slot_date 2020-01-01）默认落到今天：仅「今天」高亮
    const onCards = quick().filter((q) => q.classes().includes("on"));
    expect(onCards).toHaveLength(1);
    expect(onCards[0]!.text()).toContain("今天");

    // 手动输入非快捷卡日期 → 快捷卡高亮自动取消
    const custom = wrapper.find('input[aria-label="其他预约日期"]');
    await custom.setValue(isoOf(new Date(Date.now() + 5 * 86400000)));
    expect(quick().some((q) => q.classes().includes("on"))).toBe(false);

    // 输入「明天」的日期 → 对应快捷卡重新高亮（单一数据源比较）
    await custom.setValue(isoOf(new Date(Date.now() + 86400000)));
    const reOn = quick().filter((q) => q.classes().includes("on"));
    expect(reOn).toHaveLength(1);
    expect(reOn[0]!.text()).toContain("明天");
  });
});


describe("OrdersView 0.27.0 已完成单红冲入口", () => {
  it("今日已完成卡点击红冲弹窗确认后调接口并刷新看板", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.find(".void-done-link").trigger("click");
    expect(wrapper.find(".void-modal").exists()).toBe(true);
    await wrapper.find(".void-modal .void-confirm-btn").trigger("click");
    expect(wrapper.find(".void-modal").text()).toContain("请填写红冲原因");
    await wrapper.find(".void-modal .void-chip").trigger("click");
    await wrapper.find(".void-modal .void-confirm-btn").trigger("click");
    await flushPromises();
    const { voidSettlement } = await import("../../api/settlements");
    expect(voidSettlement).toHaveBeenCalledWith(77, "称错重");
    expect(wrapper.find(".void-modal").exists()).toBe(false);
    expect(wrapper.find('[role="status"]').text()).toContain("已红冲");
  });
});
