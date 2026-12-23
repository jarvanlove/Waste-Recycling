import { http } from "./http";

export interface CreditCustomer {
  customer_key: string;
  customer_name: string;
  phone: string;
  balance: string;
  last_debit_at: string | null;
}

export interface CreditList {
  items: CreditCustomer[];
  total_balance: string;
  customer_count: number;
  month_repaid?: string;
}

export interface CreditRecordItem {
  id: number;
  kind: "debit" | "credit";
  amount: string;
  balance_after: string;
  memo: string | null;
  settlement_id: number | null;
  created_at: string;
}

export interface CreditDetail {
  customer_key: string;
  customer_name: string;
  phone: string;
  balance: string;
  records: CreditRecordItem[];
}

export interface RepayPayload {
  customer_key: string;
  amount: string;
  method: "cash" | "wechat_transfer";
  memo?: string;
  idempotency_key?: string;
}

export async function fetchCredits(): Promise<CreditList> {
  const resp = await http.get<CreditList>("/admin/credits");
  return resp.data;
}

export async function fetchCreditRecords(customerKey: string): Promise<CreditDetail> {
  const resp = await http.get<CreditDetail>(
    `/admin/credits/${encodeURIComponent(customerKey)}/records`,
  );
  return resp.data;
}

export async function repayCredit(payload: RepayPayload): Promise<CreditDetail> {
  const resp = await http.post<CreditDetail>("/admin/credits/repay", payload);
  return resp.data;
}

export async function exportCreditsCsv(): Promise<Blob> {
  const resp = await http.get<Blob>("/admin/credits/export.csv", { responseType: "blob" });
  return resp.data;
}
