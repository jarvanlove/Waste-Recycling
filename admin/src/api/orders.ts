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
  address: string | null;
  created_at: string;
  summary: string;
  total_estimated: string;
  settled_amount: string | null;
  items: BoardItem[];
}

export interface Board {
  pending: BoardOrder[];
  accepted: BoardOrder[];
  done_today: BoardOrder[];
  today_settled_count: number;
  today_settled_total: string;
}

export async function fetchBoard(): Promise<Board> {
  const resp = await http.get<Board>("/admin/orders/board");
  return resp.data;
}

export async function acceptOrder(id: number): Promise<void> {
  await http.post(`/admin/orders/${id}/accept`);
}

export async function cancelOrder(id: number): Promise<void> {
  await http.post(`/admin/orders/${id}/cancel`);
}

export async function updateSlot(id: number, timeSlot: string): Promise<void> {
  await http.put(`/admin/orders/${id}/slot`, { time_slot: timeSlot });
}

export async function fetchAdminOrder(id: number): Promise<BoardOrder> {
  const resp = await http.get<BoardOrder>(`/admin/orders/${id}`);
  return resp.data;
}
