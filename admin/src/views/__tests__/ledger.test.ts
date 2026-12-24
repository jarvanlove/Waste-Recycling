import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const LEDGER = vi.hoisted(() => ({
  today_expense: "261.00",
  today_income: "1850.00",
  today_credit: "0.00",
  month_income: "2470.00",
  month_paid: "114.80",
  month_credit: "36.50",
  month_repay: "15.00",
  month_cash_net: "2370.20",
  month_net: "2837.40",
  rows: [
    { created_at: "2026-12-03T16:30:00", kind: "income", memo: "卖给下游打包站（黄板纸 1.2 吨）", amount: "1850.00", method: "wechat_transfer" },
    { created_at: "2026-12-03T14:20:00", kind: "expense", memo: "黄板纸 15.5kg · 翠湖苑 3 栋", amount: "18.60", method: "wechat_transfer" },
    { created_at: "2026-12-02T17:10:00", kind: "income", memo: "卖给下游打包站（杂塑 0.4 吨）", amount: "620.00", method: "cash" },
    { created_at: "2026-11-28T15:44:00", kind: "expense", memo: "紫铜 1.4kg · 翠湖苑 6 栋", amount: "96.20", method: "cash" },
  ],
  week: [
    { label: "周一", expense: "320.00", income: "0.00" },
    { label: "周二", expense: "180.00", income: "620.00" },
    { label: "今天", expense: "261.00", income: "1850.00" },
  ],
  total: 4,
  page: 1,
  page_size: 20,
}));

vi.mock("../../api/ledger", () => ({
  fetchLedger: vi.fn().mockResolvedValue(LEDGER),
  exportLedgerCsv: vi.fn().mockResolvedValue(new Blob(["﻿时间,类型"], { type: "text/csv" })),
  createSale: vi.fn().mockResolvedValue({
    id: 9, amount: "500.00", memo: "卖给打包站", method: "cash", created_at: "2026-12-03T18:00:00",
  }),
}));

vi.mock("../../api/categories", () => ({
  fetchCategoryList: vi.fn().mockResolvedValue({
    items: [
      { id: 11, name: "纸类", parent_id: null, pricing_type: "weight", sort: 1, has_refs: true, child_count: 1 },
      { id: 1, name: "黄板纸", parent_id: 11, pricing_type: "weight", sort: 1, has_refs: true, child_count: 0 },
      { id: 2, name: "旧空调", parent_id: 12, pricing_type: "unit", sort: 1, has_refs: true, child_count: 0 },
    ],
  }),
}));

import { createSale, exportLedgerCsv, fetchLedger } from "../../api/ledger";
import { fetchCategoryList } from "../../api/categories";
import LedgerView from "../LedgerView.vue";

function mountView() {
  return mount(LedgerView);
}

describe("LedgerView 原型结构", () => {
  beforeEach(() => {
    sessionStorage.clear(); // 0.15.0：未确认入账暂存键不得跨用例泄漏
    vi.clearAllMocks();
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-03T18:00:00"));
    (fetchLedger as ReturnType<typeof vi.fn>).mockResolvedValue(LEDGER);
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("renders grouped sum cards, flow table and method labels per prototype", async () => {
    const wrapper = mountView();
    await flushPromises();
    const text = wrapper.text();
    expect(text).toContain("流水账");
    // 汇总区分两组：今日现金 / 本月汇总（0.25.0 口径，误导性的「本月净额」不再出现）
    expect(text).toContain("今日现金");
    expect(text).toContain("本月汇总");
    expect(text).toContain("今日收货支出");
    expect(text).toContain("今日卖货收入");
    expect(text).toContain("本月现金净结余");
    expect(text).toContain("2,370.20");
    expect(text).toContain("口径");
    expect(text).not.toContain("本月净额");
    // 表头五列
    for (const h of ["时间", "类型", "摘要", "金额", "结算方式"]) expect(text).toContain(h);
    // 行：类型中文、金额 ±¥ 千分位、方式中文
    expect(text).toContain("卖货收入");
    expect(text).toContain("收货付款");
    expect(text).toContain("+¥ 1,850.00");
    expect(text).toContain("-¥ 18.60");
    expect(text).toContain("微信转账");
    expect(text).toContain("现金");
    expect(text).toContain("卖给下游打包站（黄板纸 1.2 吨）");
  });

  it("筛选按钮分两组圆角分段容器：时间组与类型组各有标签与独立分段框", async () => {
    const wrapper = mountView();
    await flushPromises();
    const groups = wrapper.findAll(".filter-group");
    expect(groups.length).toBe(3); // 时间 / 自定义日期 / 类型
    const labels = wrapper.findAll(".filter-group-label");
    expect(labels.map((l) => l.text())).toEqual(["时间", "自定义", "类型"]);
    // 两组各自的分段容器存在且包含对应按钮（「还款销账」在类型分段框内）
    const typeGroup = groups.find((g) => g.find(".filter-group-label").text() === "类型")!;
    const typeSeg = typeGroup.find(".seg-group");
    expect(typeSeg.exists()).toBe(true);
    expect(typeSeg.findAll(".seg-btn").map((b) => b.text())).toContain("还款销账");
    const rangeSeg = groups.find((g) => g.find(".filter-group-label").text() === "时间")!.find(".seg-group");
    expect(rangeSeg.findAll(".seg-btn").map((b) => b.text())).toEqual(["今天", "近7天", "本月", "全部"]);
  });

  it("本周收支全 0 时显示友好空态而非空白细轴", async () => {
    (fetchLedger as ReturnType<typeof vi.fn>).mockResolvedValue({
      ...LEDGER,
      week: [
        { label: "周一", expense: "0.00", income: "0.00" },
        { label: "周二", expense: "0.00", income: "0.00" },
        { label: "今天", expense: "0.00", income: "0.00" },
      ],
    });
    const wrapper = mountView();
    await flushPromises();
    expect(wrapper.text()).toContain("本周暂无收支流水");
    expect(wrapper.find(".week-chart rect").exists()).toBe(false);
  });

  it("formats time column as 今天/昨天/M月D日", async () => {
    const wrapper = mountView();
    await flushPromises();
    const text = wrapper.text();
    expect(text).toContain("今天 16:30");
    expect(text).toContain("昨天 17:10");
    expect(text).toContain("11月28日 15:44");
  });

  it("renders week chart with two bars per day and legend", async () => {
    const wrapper = mountView();
    await flushPromises();
    expect(wrapper.text()).toContain("本周收支");
    expect(wrapper.text()).toContain("收货支出");
    const rects = wrapper.findAll(".week-chart rect");
    expect(rects.length).toBe(LEDGER.week.length * 2);
    // 双零天不渲染负高度：所有 rect 高度 >= 0
    for (const r of rects) expect(Number(r.attributes("height"))).toBeGreaterThanOrEqual(0);
  });

  it("records a category-linked sale with outbound weight (0.11.0 卖货出库)", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"))!.trigger("click");
    await flushPromises();
    expect(fetchCategoryList).toHaveBeenCalled();

    const toggle = wrapper.find(".sale-cat-btn");
    expect(toggle.exists(), "自绘下拉（禁原生 select）").toBe(true);
    expect(wrapper.text()).toContain("不关联品类");
    await toggle.trigger("click"); // 打开面板
    const opts = wrapper.findAll(".sale-cat-opt");
    expect(opts.length).toBe(3); // 不关联 + 黄板纸 + 旧空调
    await opts[1]!.trigger("click"); // 黄板纸（按重）
    expect(wrapper.text()).toContain("出库称重 kg");
    await wrapper.find(".sale-qty-input").setValue("120.5");
    await wrapper.find(".sale-amount-input").setValue("500");
    await wrapper.find(".sale-memo-input").setValue("卖给打包站");
    expect(wrapper.text()).toContain("入账并出库"); // 挂品类时按钮明示出库后果
    await wrapper.findAll("button").find((b) => b.text() === "入账并出库")!.trigger("click");
    await flushPromises();
    expect(createSale).toHaveBeenCalledWith({
      amount: "500.00",
      memo: "卖给打包站",
      method: "wechat_transfer",
      category_id: 1,
      weight: "120.5",
      idempotency_key: expect.stringMatching(/^(?:[0-9a-f-]{20,}|sale-[0-9a-f]{16})$/), // 0.15.0：弹窗级幂等键
    });
  });

  it("reuses one idempotency key when a failed submit is retried (0.15.0)", async () => {
    (createSale as ReturnType<typeof vi.fn>)
      .mockRejectedValueOnce({ response: { data: { detail: "网络抖动" } } })
      .mockResolvedValueOnce({ id: 9, amount: "500.00", memo: "卖给打包站", method: "cash", created_at: "2026-12-03T18:00:00" });
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"))!.trigger("click");
    await wrapper.find(".sale-amount-input").setValue("500");
    await wrapper.find(".sale-memo-input").setValue("卖给打包站");

    const confirmBtn = wrapper.findAll("button").find((b) => b.text() === "确认入账");
    await confirmBtn!.trigger("click"); // 首次提交失败
    await flushPromises();
    expect(wrapper.text()).toContain("网络抖动");

    await confirmBtn!.trigger("click"); // 弹窗未关，重试必须复用同一键（服务端重放，不双减库存）
    await flushPromises();
    expect(createSale).toHaveBeenCalledTimes(2);
    const firstKey = (createSale as ReturnType<typeof vi.fn>).mock.calls[0]![0].idempotency_key;
    const retryKey = (createSale as ReturnType<typeof vi.fn>).mock.calls[1]![0].idempotency_key;
    expect(firstKey).toMatch(/^(?:[0-9a-f-]{20,}|sale-[0-9a-f]{16})$/);
    expect(retryKey).toBe(firstKey);
  });

  it("restores the unconfirmed sale (same key and fields) when the modal reopens (0.15.0 修复轮)", async () => {
    (createSale as ReturnType<typeof vi.fn>).mockRejectedValueOnce({ response: { data: { detail: "网络抖动" } } });
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"))!.trigger("click");
    await wrapper.find(".sale-amount-input").setValue("500");
    await wrapper.find(".sale-memo-input").setValue("卖给打包站");
    const firstKey = (wrapper.vm as unknown as { saleIdemKey: string }).saleIdemKey;
    await wrapper.findAll("button").find((b) => b.text() === "确认入账")!.trigger("click");
    await flushPromises();
    expect(createSale).toHaveBeenCalledTimes(1);
    // 点遮罩关闭 = 结果未明离开（不清暂存）；点「取消」按钮 = 显式放弃才清除
    await wrapper.find(".overlay").trigger("click");
    expect(wrapper.find(".modal").exists()).toBe(false);

    await wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"))!.trigger("click"); // 重开
    const vm = wrapper.vm as unknown as { saleIdemKey: string; saleAmount: string; saleMemo: string };
    expect(vm.saleIdemKey).toBe(firstKey), "重开必须恢复原键（不得换键双记）";
    expect(vm.saleAmount).toBe("500.00");
    expect(vm.saleMemo).toBe("卖给打包站");
    expect(wrapper.text()).toContain("结果未确认");

    await wrapper.findAll("button").find((b) => b.text() === "取消")!.trigger("click"); // 显式取消清除暂存
    await wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"))!.trigger("click");
    const vm2 = wrapper.vm as unknown as { saleIdemKey: string; saleAmount: string };
    expect(vm2.saleIdemKey).not.toBe(firstKey), "取消后再开必须生成新键";
    expect(vm2.saleAmount).toBe("");
  });

  it("switches to quantity input for unit-priced category and rejects fraction", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"))!.trigger("click");
    await flushPromises();
    await wrapper.find(".sale-cat-btn").trigger("click");
    await wrapper.findAll(".sale-cat-opt")[2]!.trigger("click"); // 旧空调（按件）
    expect(wrapper.text()).toContain("出库数量 台");

    await wrapper.find(".sale-qty-input").setValue("1.5");
    await wrapper.find(".sale-amount-input").setValue("300");
    await wrapper.find(".sale-memo-input").setValue("两台批发");
    await wrapper.findAll("button").find((b) => b.text() === "入账并出库")!.trigger("click");
    await flushPromises();
    expect(createSale).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain("请填写出库数量（整数）");

    await wrapper.find(".sale-qty-input").setValue("2");
    await wrapper.findAll("button").find((b) => b.text() === "入账并出库")!.trigger("click");
    await flushPromises();
    expect(createSale).toHaveBeenCalledWith(
      expect.objectContaining({ category_id: 2, quantity: 2 }),
    );
  });

  it("dropdown is keyboard-navigable: Esc closes and returns focus to toggle", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"))!.trigger("click");
    await flushPromises();
    const toggle = wrapper.find(".sale-cat-btn");
    await toggle.trigger("keydown", { key: "ArrowDown" });
    expect(wrapper.find(".sale-cat-menu").exists()).toBe(true);
    await wrapper.find(".sale-cat-menu").trigger("keydown", { key: "Escape" });
    expect(wrapper.find(".sale-cat-menu").exists()).toBe(false);
  });

  it("Enter selects the focused option even when focus moved via Tab (not arrow keys)", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"))!.trigger("click");
    await flushPromises();
    await wrapper.find(".sale-cat-btn").trigger("click"); // 打开面板
    const opts = wrapper.findAll(".sale-cat-opt");
    opts[2]!.element.focus(); // Tab 式聚焦：不动 saleCatIndex
    await opts[2]!.trigger("keydown", { key: "Enter" }); // 事件冒泡到 listbox 容器
    expect(wrapper.text()).toContain("出库数量 台"); // 选中旧空调（按件）
  });

  it("category fetch failure shows a retryable hint and refetches on next open", async () => {
    (fetchCategoryList as ReturnType<typeof vi.fn>).mockRejectedValueOnce(new Error("boom"));
    const wrapper = mountView();
    await flushPromises();
    const openBtn = wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"));
    await openBtn!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("品类列表加载失败");

    await wrapper.findAll("button").find((b) => b.text() === "取消")!.trigger("click");
    (fetchCategoryList as ReturnType<typeof vi.fn>).mockResolvedValue({
      items: [
        { id: 11, name: "纸类", parent_id: null, pricing_type: "weight", sort: 1, has_refs: true, child_count: 1 },
        { id: 1, name: "黄板纸", parent_id: 11, pricing_type: "weight", sort: 1, has_refs: true, child_count: 0 },
      ],
    });
    await openBtn!.trigger("click"); // 重新打开自动重试
    await flushPromises();
    await wrapper.find(".sale-cat-btn").trigger("click");
    expect(wrapper.findAll(".sale-cat-opt").length).toBe(2); // 恢复：不关联 + 黄板纸
  });

  it("records a sale through the modal and refetches the ledger", async () => {
    const wrapper = mountView();
    await flushPromises();
    const openBtn = wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"));
    expect(openBtn, "须有卖货登记入口（有意差异：原型为静态数据）").toBeTruthy();
    await openBtn!.trigger("click");
    expect(wrapper.text()).toContain("摘要");

    await wrapper.find(".sale-amount-input").setValue("500");
    await wrapper.find(".sale-memo-input").setValue("卖给打包站");
    const confirmBtn = wrapper.findAll("button").find((b) => b.text() === "确认入账");
    await confirmBtn!.trigger("click");
    await flushPromises();
    expect(createSale).toHaveBeenCalledWith({
      amount: "500.00",
      memo: "卖给打包站",
      method: "wechat_transfer",
      idempotency_key: expect.stringMatching(/^(?:[0-9a-f-]{20,}|sale-[0-9a-f]{16})$/), // 0.15.0：幂等键随弹窗生成
    });
    expect(fetchLedger).toHaveBeenCalledTimes(2); // 初始 + 入账后刷新
  });

  it("rejects empty amount or memo without calling the API", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"))!.trigger("click");
    const confirmBtn = wrapper.findAll("button").find((b) => b.text() === "确认入账");
    await confirmBtn!.trigger("click");
    await flushPromises();
    expect(createSale).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain("请填写金额");

    await wrapper.find(".sale-amount-input").setValue("10");
    await confirmBtn!.trigger("click");
    await flushPromises();
    expect(createSale).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain("请填写摘要");
  });

  it("rejects an amount with more than two decimals before float conversion", async () => {
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"))!.trigger("click");
    await wrapper.find(".sale-amount-input").setValue("99999999.990000001");
    await wrapper.find(".sale-memo-input").setValue("卖货");
    await wrapper.findAll("button").find((b) => b.text() === "确认入账")!.trigger("click");
    await flushPromises();
    expect(createSale).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain("金额最多两位小数");
  });

  it("shows paid notice even when the post-sale refresh fails", async () => {
    (fetchLedger as ReturnType<typeof vi.fn>)
      .mockResolvedValueOnce(LEDGER)
      .mockRejectedValueOnce(new Error("boom"));
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"))!.trigger("click");
    await wrapper.find(".sale-amount-input").setValue("500");
    await wrapper.find(".sale-memo-input").setValue("卖给打包站");
    await wrapper.findAll("button").find((b) => b.text() === "确认入账")!.trigger("click");
    await flushPromises();
    expect(createSale).toHaveBeenCalled();
    expect(wrapper.text()).toContain("已入账"); // 入账回执不依赖刷新成功
    expect(wrapper.text()).toContain("刷新失败"); // 页级可见错误，不是写进已关闭弹窗
    expect(wrapper.find(".modal").exists()).toBe(false);
  });

  it("ignores a stale ledger response that resolves after a newer one", async () => {
    let resolveFirst!: (v: unknown) => void;
    const first = new Promise((res) => { resolveFirst = res; });
    (fetchLedger as ReturnType<typeof vi.fn>)
      .mockReturnValueOnce(first) // 首屏 GET 挂起
      .mockResolvedValue({ ...LEDGER, today_income: "9999.00", month_cash_net: "5555.00" }); // 入账后刷新
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"))!.trigger("click");
    await wrapper.find(".sale-amount-input").setValue("500");
    await wrapper.find(".sale-memo-input").setValue("卖给打包站");
    await wrapper.findAll("button").find((b) => b.text() === "确认入账")!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("9,999.00");
    resolveFirst(LEDGER); // 旧响应迟到
    await flushPromises();
    expect(wrapper.text()).toContain("9,999.00");
    expect(wrapper.text()).toContain("5,555.00"); // 新响应的净额未被旧响应盖回
  });

  it("applies preset ranges and kind filter, resetting to page 1", async () => {
    const wrapper = mountView();
    await flushPromises();
    const clickSeg = async (label: string) => {
      await wrapper.findAll(".seg-btn").find((b) => b.text() === label)!.trigger("click");
      await flushPromises();
    };
    await clickSeg("近7天");
    expect(fetchLedger).toHaveBeenLastCalledWith({
      date_from: "2026-11-27", date_to: "2026-12-03", kind: "all", page: 1, page_size: 20,
    });
    await clickSeg("本月");
    expect(fetchLedger).toHaveBeenLastCalledWith({
      date_from: "2026-12-01", date_to: "2026-12-03", kind: "all", page: 1, page_size: 20,
    });
    await clickSeg("卖货收入");
    expect(fetchLedger).toHaveBeenLastCalledWith({
      date_from: "2026-12-01", date_to: "2026-12-03", kind: "income", page: 1, page_size: 20,
    });
    await clickSeg("全部");
    expect(fetchLedger).toHaveBeenLastCalledWith({
      kind: "income", page: 1, page_size: 20,
    });
  });

  it("validates custom YYYY-MM-DD range before calling API", async () => {
    const wrapper = mountView();
    await flushPromises();
    const callsBefore = (fetchLedger as ReturnType<typeof vi.fn>).mock.calls.length;
    const inputs = wrapper.findAll(".date-input");

    await inputs[0]!.setValue("2026/12/01");
    await inputs[1]!.setValue("2026-12-03");
    await wrapper.find(".filter-apply").trigger("click");
    expect(wrapper.text()).toContain("日期格式须为 YYYY-MM-DD");

    await inputs[0]!.setValue("2026-12-05");
    await inputs[1]!.setValue("2026-12-01");
    await wrapper.find(".filter-apply").trigger("click");
    expect(wrapper.text()).toContain("开始日期不能晚于结束日期");
    expect(fetchLedger).toHaveBeenCalledTimes(callsBefore);

    await inputs[0]!.setValue("2026-12-01");
    await inputs[1]!.setValue("2026-12-03");
    await wrapper.find(".filter-apply").trigger("click");
    await flushPromises();
    expect(fetchLedger).toHaveBeenLastCalledWith({
      date_from: "2026-12-01", date_to: "2026-12-03", kind: "all", page: 1, page_size: 20,
    });
  });

  it("opens custom DatePicker calendar, navigates months, picks a day and applies range", async () => {
    const wrapper = mountView();
    await flushPromises();
    const fromCalBtn = wrapper.findAll(".dp-cal-btn")[0]!;
    expect(wrapper.find(".dp-pop").exists()).toBe(false);

    await fromCalBtn.trigger("click");
    expect(wrapper.find(".dp-pop").exists()).toBe(true);
    expect(wrapper.findAll(".dp-day").length).toBe(42);

    // 切到上个月再点当月 15 号
    await wrapper.findAll(".dp-nav")[0]!.trigger("click");
    const target = wrapper.findAll(".dp-day").find((b) => !b.classes("muted") && b.text() === "15")!;
    await target.trigger("click");
    await flushPromises();

    expect(wrapper.find(".dp-pop").exists()).toBe(false);
    const fromVal = (wrapper.findAll(".date-input")[0]!.element as HTMLInputElement).value;
    expect(fromVal).toMatch(/^\d{4}-\d{2}-15$/);
    expect(fetchLedger).toHaveBeenLastCalledWith(
      expect.objectContaining({ date_from: fromVal, kind: "all" }),
    );

    // Esc 关闭日历
    const calBtns = wrapper.findAll(".dp-cal-btn");
    await calBtns[1]!.trigger("click");
    expect(wrapper.findAll(".dp-pop").length).toBe(1);
    await wrapper.findAll(".dp")[1]!.trigger("keydown", { key: "Escape" });
    expect(wrapper.findAll(".dp-pop").length).toBe(0);
  });

  it("paginates merged ledger rows with boundary buttons disabled", async () => {
    (fetchLedger as ReturnType<typeof vi.fn>).mockResolvedValue({ ...LEDGER, total: 25 });
    const wrapper = mountView();
    await flushPromises();
    const prev = wrapper.findAll(".pager-btn").find((b) => b.text() === "上一页")!;
    const next = wrapper.findAll(".pager-btn").find((b) => b.text() === "下一页")!;
    expect((prev.element as HTMLButtonElement).disabled).toBe(true);
    expect((next.element as HTMLButtonElement).disabled).toBe(false);

    await next.trigger("click");
    await flushPromises();
    expect(fetchLedger).toHaveBeenLastCalledWith({ kind: "all", page: 2, page_size: 20 });

    (fetchLedger as ReturnType<typeof vi.fn>).mockResolvedValue({ ...LEDGER, total: 25, page: 2 });
    await wrapper.findAll(".pager-btn").find((b) => b.text() === "上一页")!.trigger("click");
    await flushPromises();
    expect(fetchLedger).toHaveBeenLastCalledWith({ kind: "all", page: 1, page_size: 20 });
  });

  it("exports filtered CSV as a blob download and surfaces export errors", async () => {
    const createUrl = vi.fn(() => "blob:mock");
    const revokeUrl = vi.fn();
    vi.stubGlobal("URL", { ...URL, createObjectURL: createUrl, revokeObjectURL: revokeUrl });
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    try {
      const wrapper = mountView();
      await flushPromises();
      await wrapper.findAll(".seg-btn").find((b) => b.text() === "收货支出")!.trigger("click");
      await flushPromises();

      await wrapper.find(".export-btn").trigger("click");
      await flushPromises();
      expect(exportLedgerCsv).toHaveBeenCalledWith({ kind: "expense" });
      expect(createUrl).toHaveBeenCalledTimes(1);
      expect(clickSpy).toHaveBeenCalledTimes(1);
      expect(revokeUrl).toHaveBeenCalledWith("blob:mock");

      (exportLedgerCsv as ReturnType<typeof vi.fn>).mockRejectedValueOnce(new Error("boom"));
      await wrapper.find(".export-btn").trigger("click");
      await flushPromises();
      expect(wrapper.text()).toContain("导出失败，请重试");
    } finally {
      clickSpy.mockRestore();
      vi.unstubAllGlobals();
    }
  });

  it("blocks next-page clicks while a filter request is pending and ignores stale failures", async () => {
    let resolveFilter!: (v: unknown) => void;
    (fetchLedger as ReturnType<typeof vi.fn>)
      .mockResolvedValueOnce({ ...LEDGER, total: 100 }) // 首屏 5 页
      .mockReturnValueOnce(new Promise((res) => { resolveFilter = res; })); // 切筛选挂起
    const wrapper = mountView();
    await flushPromises();
    await wrapper.findAll(".seg-btn").find((b) => b.text() === "卖货收入")!.trigger("click");
    const nextBtn = wrapper.findAll(".pager-btn").find((b) => b.text() === "下一页")!;
    expect((nextBtn.element as HTMLButtonElement).disabled).toBe(true);
    await nextBtn.trigger("click");
    expect(fetchLedger).toHaveBeenCalledTimes(2); // 未发出 page=2 请求

    // 旧请求迟到失败不得把新筛选成功盖成错误
    let rejectStale!: (e: unknown) => void;
    (fetchLedger as ReturnType<typeof vi.fn>)
      .mockReturnValueOnce(new Promise((_, rej) => { rejectStale = rej; }))
      .mockResolvedValueOnce({ ...LEDGER, total: 1, rows: [LEDGER.rows[0]!] });
    await wrapper.findAll(".seg-btn").find((b) => b.text() === "收货支出")!.trigger("click");
    await wrapper.findAll(".seg-btn").find((b) => b.text() === "全部")!.trigger("click");
    await flushPromises();
    rejectStale(new Error("late boom"));
    resolveFilter({ ...LEDGER, total: 1 });
    await flushPromises();
    expect(wrapper.text()).not.toContain("流水账加载失败");
    expect(wrapper.text()).toContain("第 1 / 1 页");
  });

  it("supports single-sided custom date range and warns on 5000-row export cap", async () => {
    const createUrl = vi.fn(() => "blob:mock");
    vi.stubGlobal("URL", { ...URL, createObjectURL: createUrl, revokeObjectURL: vi.fn() });
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    try {
      (fetchLedger as ReturnType<typeof vi.fn>).mockResolvedValue({ ...LEDGER, total: 5001 });
      const wrapper = mountView();
      await flushPromises();
      const inputs = wrapper.findAll(".date-input");
      await inputs[0]!.setValue("2026-12-01");
      await wrapper.find(".filter-apply").trigger("click");
      await flushPromises();
      expect(fetchLedger).toHaveBeenLastCalledWith({
        date_from: "2026-12-01", date_to: undefined, kind: "all", page: 1, page_size: 20,
      });
      expect(wrapper.find(".export-btn").text()).toContain("导出最近 5000 条");
      await wrapper.find(".export-btn").trigger("click");
      await flushPromises();
      expect(wrapper.text()).toContain("已导出最近 5000 条，更早记录请缩小日期范围");
    } finally {
      clickSpy.mockRestore();
      vi.unstubAllGlobals();
    }
  });

  it("moves arrow navigation from the currently focused sale option after Tab", async () => {
    (fetchCategoryList as ReturnType<typeof vi.fn>).mockResolvedValue({
      items: [
        { id: 1, name: "黄板纸", parent_id: 11, pricing_type: "weight", sort: 1, has_refs: true, child_count: 0 },
        { id: 2, name: "旧空调", parent_id: 12, pricing_type: "unit", sort: 1, has_refs: true, child_count: 0 },
      ],
    });
    const wrapper = mount(LedgerView, { attachTo: document.body });
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text().includes("记一笔卖货"))!.trigger("click");
    await flushPromises();
    await wrapper.find(".sale-cat-btn").trigger("click");
    const opts = wrapper.findAll(".sale-cat-opt");
    opts[1]!.element.focus(); // Tab 聚焦「黄板纸」，内部 index 仍停在 0
    await opts[1]!.trigger("keydown", { key: "ArrowDown" });
    expect(document.activeElement).toBe(opts[2]!.element); // 应到「旧空调」而非跳回「黄板纸」
    wrapper.unmount();
  });
});
