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
  recent: InventoryFlow[]; // 最近入库流水，上限 20 条
}

export async function fetchInventory(): Promise<Inventory> {
  const resp = await http.get<Inventory>("/inventory");
  return resp.data;
}
