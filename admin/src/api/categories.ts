import { http } from "./http";

export interface CategoryItem {
  id: number;
  name: string;
  parent_id: number | null;
  pricing_type: "weight" | "unit";
  sort: number;
  has_refs: boolean;
  child_count: number;
  unit: string;
  is_system?: boolean;
}

export interface CategoriesList {
  items: CategoryItem[];
}

export async function fetchCategoryList(): Promise<CategoriesList> {
  const resp = await http.get<CategoriesList>("/categories");
  return resp.data;
}

export async function createCategory(payload: {
  name: string;
  parent_id?: number | null;
  pricing_type?: "weight" | "unit";
  unit?: string;
}): Promise<CategoryItem> {
  const resp = await http.post<CategoryItem>("/categories", payload);
  return resp.data;
}

export async function updateCategory(
  id: number,
  payload: { name?: string; pricing_type?: "weight" | "unit"; unit?: string },
): Promise<CategoryItem> {
  const resp = await http.put<CategoryItem>(`/categories/${id}`, payload);
  return resp.data;
}

export async function deleteCategory(id: number): Promise<{ ok: boolean }> {
  const resp = await http.delete<{ ok: boolean }>(`/categories/${id}`);
  return resp.data;
}
