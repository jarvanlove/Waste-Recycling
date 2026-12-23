import { http } from "./http";

export interface MixedBatchItem {
  category_id: number;
  category_name: string;
  weight: string;
  created_at: string;
}

export interface MixedBatch {
  id: number;
  batch_no: string;
  order_id: number | null;
  gross_amount: string;
  discount_amount: string;
  amount: string;
  method: string;
  total_weight: string;
  remaining_weight: string;
  sorted_weight: string;
  loss_weight: string;
  status: "open" | "closed";
  contact_name: string;
  contact_phone: string;
  memo: string | null;
  created_at: string;
  items: MixedBatchItem[];
}

export interface MixedBatchList {
  items: MixedBatch[];
  total: number;
  open_count: number;
}

export interface MixedCreatePayload {
  total_weight: string;
  gross_amount: string;
  discount_amount?: string;
  method: "cash" | "wechat_transfer" | "credit";
  contact_name?: string;
  contact_phone?: string;
  memo?: string;
  idempotency_key?: string;
}

export interface MixedSortPayload {
  items: { category_id: number; weight: string }[];
  close_remaining?: boolean;
  idempotency_key?: string;
}

export async function fetchMixedBatches(status: "all" | "open" | "closed" = "all"): Promise<MixedBatchList> {
  const resp = await http.get<MixedBatchList>("/admin/mixed-batches", { params: { status } });
  return resp.data;
}

export async function createMixedBatch(payload: MixedCreatePayload): Promise<MixedBatch> {
  const resp = await http.post<MixedBatch>("/admin/mixed-batches", payload);
  return resp.data;
}

export async function sortMixedBatch(id: number, payload: MixedSortPayload): Promise<MixedBatch> {
  const resp = await http.post<MixedBatch>(`/admin/mixed-batches/${id}/sort`, payload);
  return resp.data;
}
