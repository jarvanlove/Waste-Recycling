import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

const LIST = vi.hoisted(() => ({
  items: [
    { customer_key: "p:13800001111", customer_name: "张大姐", phone: "13800001111", balance: "36.50", last_debit_at: "2026-12-23T10:00:00" },
    { customer_key: "u:7", customer_name: "李师傅", phone: "13911112222", balance: "12.00", last_debit_at: "2026-12-23T11:00:00" },
  ],
  total_balance: "48.50",
  customer_count: 2,
  month_repaid: "15.00",
}));

const DETAIL = vi.hoisted(() => ({
  customer_key: "p:13800001111",
  customer_name: "张大姐",
  phone: "13800001111",
  balance: "36.50",
  records: [
    { id: 1, kind: "debit", amount: "36.50", balance_after: "36.50", memo: "张大姐 称重赊账", settlement_id: 3, created_at: "2026-12-23T10:00:00" },
  ],
}));

const UPDATED = vi.hoisted(() => ({
  ...DETAIL,
  balance: "28.00",
  records: [
    { id: 1, kind: "debit", amount: "36.50", balance_after: "36.50", memo: "张大姐 称重赊账", settlement_id: 3, created_at: "2026-12-23T10:00:00" },
    { id: 2, kind: "credit", amount: "8.50", balance_after: "28.00", memo: "张大姐 还款（微信转账）", settlement_id: null, created_at: "2026-12-23T12:00:00" },
  ],
}));
let repaid = false;

vi.mock("../../api/credits", () => ({
  fetchCredits: vi.fn().mockResolvedValue(LIST),
  fetchCreditRecords: vi.fn().mockImplementation(() => Promise.resolve(repaid ? UPDATED : DETAIL)),
  repayCredit: vi.fn().mockImplementation(() => { repaid = true; return Promise.resolve(UPDATED); }),
  exportCreditsCsv: vi.fn().mockResolvedValue(new Blob(["csv"])),
}));

const pushSpy = vi.hoisted(() => vi.fn());
vi.mock("vue-router", () => ({
  useRouter: () => ({ push: pushSpy }),
}));

import { repayCredit } from "../../api/credits";
import CreditsView from "../CreditsView.vue";

describe("CreditsView 欠款管理", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    repaid = false;
  });

  it("renders summary, auto-selects first customer and blocks overpayment", async () => {
    const wrapper = mount(CreditsView);
    await flushPromises();
    expect(wrapper.text()).toContain("¥48.50");
    expect(wrapper.text()).toContain("2 人");
    expect(wrapper.text()).toContain("张大姐 往来账本");
    expect(wrapper.text()).toContain("当前欠款 ¥36.50");

    const input = wrapper.find('input[aria-label="还款金额"]');
    await input.setValue("40");
    expect(wrapper.text()).toContain("还款金额超过当前欠款");
    const btn = wrapper.findAll("button").find((b) => b.text().includes("确认记还款"))!;
    expect((btn.element as HTMLButtonElement).disabled).toBe(true);
    await btn.trigger("click");
    expect(repayCredit).not.toHaveBeenCalled();
  });

  it("submits repayment with idempotency key, refreshes list and emits credits-changed", async () => {
    const emitted: string[] = [];
    const listener = () => emitted.push("changed");
    window.addEventListener("credits-changed", listener);
    const wrapper = mount(CreditsView);
    await flushPromises();
    await wrapper.find('input[aria-label="还款金额"]').setValue("8.5");
    const btn = wrapper.findAll("button").find((b) => b.text().includes("确认记还款"))!;
    expect((btn.element as HTMLButtonElement).disabled).toBe(false);
    await btn.trigger("click");
    await flushPromises();
    window.removeEventListener("credits-changed", listener);

    expect(repayCredit).toHaveBeenCalledTimes(1);
    expect(vi.mocked(repayCredit).mock.calls[0][0]).toMatchObject({
      customer_key: "p:13800001111", amount: "8.50", method: "wechat_transfer",
    });
    expect(vi.mocked(repayCredit).mock.calls[0][0].idempotency_key).toBeTruthy();
    expect(emitted.length).toBe(1);
    expect(wrapper.find('[role="status"]').text()).toContain("还款已记入账本");
    expect(wrapper.text()).toContain("-¥8.50");
  });

  it("0 客户时右栏显示引导卡（去称重结算台）并禁用导出", async () => {
    const { fetchCredits } = await import("../../api/credits");
    (fetchCredits as ReturnType<typeof vi.fn>).mockResolvedValue({
      items: [], total_balance: "0.00", customer_count: 0, month_repaid: "0.00",
    });
    const wrapper = mount(CreditsView);
    await flushPromises();

    // 引导卡：说明欠款来源 + 主按钮跳转称重结算台
    expect(wrapper.text()).toContain("称重结算选「赊账挂账」即自动记账");
    const guideBtn = wrapper.findAll("button").find((b) => b.text() === "去称重结算台")!;
    expect(guideBtn.exists()).toBe(true);
    await guideBtn.trigger("click");
    expect(pushSpy).toHaveBeenCalledWith("/desk");

    // 导出按钮禁用且禁用态样式类存在
    const exportBtn = wrapper.find("button.cr-export");
    expect((exportBtn.element as HTMLButtonElement).disabled).toBe(true);
    expect(exportBtn.classes()).toContain("cr-export-disabled");
    await exportBtn.trigger("click");
    const { exportCreditsCsv } = await import("../../api/credits");
    expect(exportCreditsCsv).not.toHaveBeenCalled();
  });
});


describe("CreditsView 0.27.0 账龄与催款复制", () => {
  beforeEach(() => {
    repaid = false;
  });

  it("账龄天数徽标标色、余额/天数排序切换与一键复制催款文案", async () => {
    const now = Date.now();
    const { fetchCredits, fetchCreditRecords } = await import("../../api/credits");
    (fetchCredits as ReturnType<typeof vi.fn>).mockResolvedValueOnce({
      items: [
        { customer_key: "u:1", customer_name: "新欠客户", phone: "13900000001", balance: "100.00", last_debit_at: new Date(now - 2 * 86400000).toISOString() },
        { customer_key: "p:2", customer_name: "老欠客户", phone: "13800000002", balance: "20.00", last_debit_at: new Date(now - 65 * 86400000).toISOString() },
      ],
      total_balance: "120.00", customer_count: 2, month_repaid: "0.00",
    });
    (fetchCreditRecords as ReturnType<typeof vi.fn>).mockResolvedValueOnce({
      ...DETAIL, customer_key: "u:1", customer_name: "新欠客户", balance: "100.00",
    });
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });

    const wrapper = mount(CreditsView);
    await flushPromises();
    const rows = () => wrapper.findAll(".cr-cust");
    expect(rows()[0].text()).toContain("新欠客户");

    await wrapper.find('[data-test="sort-age"]').trigger("click");
    expect(rows()[0].text()).toContain("老欠客户");
    expect(rows()[0].find(".age-badge").text()).toContain("65 天");
    expect(rows()[0].find(".age-red").exists()).toBe(true);

    await wrapper.find(".cr-copy-bill").trigger("click");
    await flushPromises();
    expect(writeText).toHaveBeenCalled();
    const text = writeText.mock.calls[0][0] as string;
    expect(text).toContain("仓笑");
    expect(text).toContain("新欠客户");
    expect(text).toContain("100.00");
    expect(wrapper.find('[role="status"]').text()).toContain("账单文案已复制");
  });
});
