import { http } from "./http";

export interface LlmSettings {
  llm_provider: "minimax" | "deepseek" | "rule";
  llm_primary_model: string; // 空 = 主方默认最新
  llm_backup_model: string; // 空 = 备方默认最新
  llm_auto_refresh: boolean; // true = 问答前从官方 /models 取最新（缓存 10 分钟）
  minimax_configured: boolean; // key 只回布尔，绝不外泄
  deepseek_configured: boolean;
}

export async function fetchLlmSettings(): Promise<LlmSettings> {
  const resp = await http.get<LlmSettings>("/admin/llm/settings");
  return resp.data;
}

export async function saveLlmSettings(settings: LlmSettings): Promise<LlmSettings> {
  const resp = await http.put<LlmSettings>("/admin/llm/settings", {
    llm_provider: settings.llm_provider,
    llm_primary_model: settings.llm_primary_model,
    llm_backup_model: settings.llm_backup_model,
    llm_auto_refresh: settings.llm_auto_refresh,
  });
  return resp.data;
}

export async function fetchLlmModels(provider: "minimax" | "deepseek", refresh = false): Promise<string[]> {
  // refresh=true 为手动刷新：旁路服务端 24h 缓存，保证拿到官方目录变更（对抗审查 F7）
  const resp = await http.get<{ provider: string; models: string[] }>("/admin/llm/models", {
    params: refresh ? { provider, refresh: 1 } : { provider },
  });
  return resp.data.models;
}
