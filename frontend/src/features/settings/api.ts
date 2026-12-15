import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { LLMSettingItem, LLMSettingsRead, SettingsRead, SettingsUpdate, UsageRead } from "@/lib/types";

export const useSettings = () =>
  useQuery({ queryKey: ["me", "settings"], queryFn: () => api<SettingsRead>("/me/settings") });

export function useUpdateSettings() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: SettingsUpdate) => api<SettingsRead>("/me/settings", { method: "PUT", body }),
    onSuccess: (s) => {
      qc.setQueryData(["me", "settings"], s);
      qc.invalidateQueries({ queryKey: ["me"] });
    },
  });
}

export const useUsage = () =>
  useQuery({ queryKey: ["me", "usage"], queryFn: () => api<UsageRead>("/me/usage"), refetchInterval: 60_000 });

export const useDeleteAccount = () => useMutation({ mutationFn: () => api<unknown>("/me", { method: "DELETE" }) });

export const useLLMSettings = (enabled: boolean) =>
  useQuery({
    queryKey: ["admin", "llm-settings"],
    queryFn: () => api<LLMSettingsRead>("/admin/llm-settings"),
    enabled,
  });

export function useUpdateLLMSettings() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (overrides: LLMSettingItem[]) =>
      api<LLMSettingsRead>("/admin/llm-settings", { method: "PUT", body: { overrides } }),
    onSuccess: (d) => qc.setQueryData(["admin", "llm-settings"], d),
  });
}
