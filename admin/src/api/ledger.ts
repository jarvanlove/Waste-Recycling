import { http } from "./http";

export interface LedgerRow {
  created_at: string; // ISO
  kind: "expense" | "income" | "repay";
  memo: string;
  amount: string; // 恒正
  method: string; // wechat_transfer | cash | credit
}

export interface WeekPoint {
  label: string;
  expense: string;
  income: string;
}

export interface Ledger {
  today_expense: string;
  today_income: string;
  month_net: string;
  rows: LedgerRow[];
  week: WeekPoint[];
  total: number;
  page: number;
  page_size: number;
  month_paid?: string;
  month_credit?: string;
  today_credit?: string;
  month_repay?: string;
  month_income?: string;
  month_cash_net?: string;
}

export type LedgerKind = "all" | "expense" | "income" | "repay" | "credit";

export interface LedgerQuery {
  date_from?: string; // YYYY-MM-DD，含当天
  date_to?: string; // YYYY-MM-DD，含当天
  kind?: LedgerKind;
  page?: number;
  page_size?: number;
}

export interface SaleResult {
  id: number;
  amount: string;
  memo: string;
  method: string;
  created_at: string;
}

export async function fetchLedger(params: LedgerQuery = {}): Promise<Ledger> {
  const resp = await http.get<Ledger>("/ledger", { params });
  return resp.data;
}

export async function exportLedgerCsv(
  params: Omit<LedgerQuery, "page" | "page_size"> = {},
): Promise<Blob> {
  const resp = await http.get<Blob>("/ledger/export.csv", { params, responseType: "blob" });
  return resp.data;
}

export async function createSale(payload: {
  amount: string;
  memo: string;
  method: "wechat_transfer" | "cash";
  category_id?: number; // 挂品类 = 同时记出库流水（0.11.0）
  weight?: string;
  quantity?: number;
  idempotency_key?: string; // 0.15.0：重试重放，不重复减库存
}): Promise<SaleResult> {
  const resp = await http.post<SaleResult>("/sales", payload);
  return resp.data;
}
