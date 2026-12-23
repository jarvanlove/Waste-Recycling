import { http } from "./http";

export interface SettleItemIn {
  category_id: number;
  weight?: string;
  quantity?: number;
  unit_price?: string;
}

export interface SettlementPayload {
  order_id: number | null;
  items: SettleItemIn[];
  method: "wechat_transfer" | "cash" | "credit";
  discount_amount?: string;
  remark?: string;
  contact_name?: string;
  contact_phone?: string;
  idempotency_key?: string; // 账单生命周期内固定：网络重试重放同键，服务端返回原结算
}

export interface SettlementResult {
  order_id: number;
  order_no: string;
  amount: string;
  method: string;
  gross_amount?: string | null;
  discount_amount?: string | null;
}

export interface TodaySummary {
  count: number;
  total: string;
}

export async function createSettlement(payload: SettlementPayload): Promise<SettlementResult> {
  const resp = await http.post<SettlementResult>("/settlements", payload);
  return resp.data;
}

export async function fetchTodaySummary(): Promise<TodaySummary> {
  const resp = await http.get<TodaySummary>("/settlements/today");
  return resp.data;
}
