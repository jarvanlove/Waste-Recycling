import { http } from "./http";

export interface CategoryPriceRow {
  category_id: number;
  name: string;
  parent_name: string | null;
  pricing_type: string;
  unit_price: string | null;
  unit: string | null;
}

export interface PriceChange {
  old_price: string;
  new_price: string;
  changed_at: string;
}

export async function fetchCategories(): Promise<CategoryPriceRow[]> {
  const resp = await http.get<{ items: CategoryPriceRow[] }>("/prices/categories");
  return resp.data.items;
}

export async function saveTodayPrices(
  items: { category_id: number; unit_price: string }[],
): Promise<CategoryPriceRow[]> {
  const resp = await http.put<{ items: CategoryPriceRow[] }>("/prices/today", { items });
  return resp.data.items;
}

export async function fetchChanges(categoryId: number): Promise<PriceChange[]> {
  const resp = await http.get<{ items: PriceChange[] }>("/prices/changes", {
    params: { category_id: categoryId },
  });
  return resp.data.items;
}
