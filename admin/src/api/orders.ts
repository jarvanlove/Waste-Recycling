import { http } from "./http";

export interface BoardItem {
  category_id: number;
  category_name: string;
  pricing_type: string;
  weight: string | null;
  quantity: number | null;
  unit_price: string;
  amount: string;
  unit: string;
}

export interface BoardOrder {
  id: number;
  order_no: string;
  type: string;
  status: string;
  time_slot: string | null;
  slot_date: string | null;
  address: string | null;
  created_at: string;
  summary: string;
  total_estimated: string;
  settled_amount: string | null;
  settle_method?: string | null;
  settled_at?: string | null;
  verify_code: string | null;
  contact_name: string;
  contact_phone: string;
  remark: string;
  discount_amount?: string | null;
  estimate_pending?: boolean;
  settlement_id?: number | null;
  accepted_at?: string | null;
  done_at?: string | null;
  cancelled_at?: string | null;
  items: BoardItem[];
}

export interface Board {
  pending: BoardOrder[];
  accepted: BoardOrder[];
  done_today: BoardOrder[];
  today_settled_count: number;
  today_settled_total: string;
}

export interface HistoryParams {
  status?: string;
  q?: string;
  date_from?: string;
  date_to?: string;
  page?: number;
  page_size?: number;
}

export interface HistoryResult {
  items: BoardOrder[];
  total: number;
  page: number;
  page_size: number;
}

export async function fetchBoard(): Promise<Board> {
  const resp = await http.get<Board>("/admin/orders/board");
  return resp.data;
}

export async function fetchAdminOrders(params: HistoryParams): Promise<HistoryResult> {
  const resp = await http.get<HistoryResult>("/admin/orders", { params });
  return resp.data;
}

export async function exportOrdersCsv(params: Omit<HistoryParams, "page" | "page_size">): Promise<Blob> {
  const resp = await http.get("/admin/orders/export.csv", {
    params,
    responseType: "blob",
  });
  return resp.data as Blob;
}

export async function acceptOrder(id: number): Promise<void> {
  await http.post(`/admin/orders/${id}/accept`);
}

export async function cancelOrder(id: number): Promise<void> {
  await http.post(`/admin/orders/${id}/cancel`);
}

export async function updateSlot(id: number, timeSlot: string, slotDate?: string): Promise<void> {
  await http.put(`/admin/orders/${id}/slot`, {
    time_slot: timeSlot,
    ...(slotDate ? { slot_date: slotDate } : {}),
  });
}

export async function fetchAdminOrder(id: number): Promise<BoardOrder> {
  const resp = await http.get<BoardOrder>(`/admin/orders/${id}`);
  return resp.data;
}
