import { http } from "./http";

export interface CategoryPriceRow {
  category_id: number;
  name: string;
  parent_name: string | null;
  pricing_type: string;
  unit_price: string | null;
  prev_price: string | null;
  unit: string | null;
}

export interface CategoriesResponse {
  date: string;
  published: boolean;
  items: CategoryPriceRow[];
}

export interface PriceChange {
  category_name: string;
  old_price: string;
  new_price: string;
  changed_at: string;
}

export async function fetchCategories(): Promise<CategoriesResponse> {
  const resp = await http.get<CategoriesResponse>("/prices/categories");
  return resp.data;
}

export async function saveTodayPrices(
  items: { category_id: number; unit_price: string }[],
): Promise<CategoriesResponse> {
  const resp = await http.put<CategoriesResponse>("/prices/today", { items });
  return resp.data;
}

export async function publishToday(): Promise<CategoriesResponse> {
  const resp = await http.post<CategoriesResponse>("/prices/today/publish");
  return resp.data;
}

export async function fetchChanges(categoryId?: number): Promise<PriceChange[]> {
  const resp = await http.get<{ items: PriceChange[] }>("/prices/changes", {
    params: categoryId === undefined ? {} : { category_id: categoryId },
  });
  return resp.data.items;
}

export interface TodayPriceItem {
  category_id: number;
  category_name: string;
  parent_name: string | null;
  pricing_type: string;
  unit_price: string;
  prev_price: string | null;
  unit: string;
}

export interface TodayPrices {
  date: string;
  effective_date: string | null;
  items: TodayPriceItem[];
}

export async function fetchTodayPrices(): Promise<TodayPrices> {
  const resp = await http.get<TodayPrices>("/prices/today");
  return resp.data;
}
