import { http } from "./http";

export interface SiteInfo {
  name: string;
  hours: string;
  addr: string;
  phone: string;
}

export async function fetchSite(): Promise<SiteInfo> {
  const resp = await http.get<SiteInfo>("/site");
  return resp.data;
}

export async function saveSite(site: SiteInfo): Promise<SiteInfo> {
  const resp = await http.put<SiteInfo>("/site", site);
  return resp.data;
}
