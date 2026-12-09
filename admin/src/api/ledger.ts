import { http } from "./http";

export interface LedgerRow {
  created_at: string; // ISO
  kind: "expense" | "income";
  memo: string;
  amount: string; // 恒正
  method: string; // wechat_transfer | cash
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
}

export interface SaleResult {
  id: number;
  amount: string;
  memo: string;
  method: string;
  created_at: string;
}

export async function fetchLedger(): Promise<Ledger> {
  const resp = await http.get<Ledger>("/ledger");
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
