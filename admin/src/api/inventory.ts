import { http } from "./http";

export interface InventoryItem {
  category_id: number;
  name: string;
  parent_name: string;
  pricing_type: "weight" | "unit";
  total_weight: string; // 两位小数字符串
  total_quantity: number;
  last_in_at: string; // ISO
}

export interface InventoryFlow {
  id: number;
  category_name: string;
  direction: "in" | "out";
  weight: string | null;
  quantity: number | null;
  sale_id?: number | null; // 0.15.0：卖货出库对账外键（入库流水为 null）
  note: string | null;
  created_at: string; // ISO
}

export interface Inventory {
  total_categories: number;
  total_weight: string;
  total_quantity: number;
  items: InventoryItem[];
  recent: InventoryFlow[];
  recent_total: number;
  recent_page: number;
  recent_page_size: number;
}

export type FlowDirection = "in" | "out";

export interface InventoryQuery {
  category_id?: number;
  direction?: FlowDirection;
  page?: number;
  page_size?: number;
}

export async function fetchInventory(params: InventoryQuery = {}): Promise<Inventory> {
  const resp = await http.get<Inventory>("/inventory", { params });
  return resp.data;
}
