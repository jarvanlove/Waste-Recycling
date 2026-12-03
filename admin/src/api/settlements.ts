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
  method: "wechat_transfer" | "cash";
}

export interface SettlementResult {
  order_id: number;
  order_no: string;
  amount: string;
  method: string;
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
