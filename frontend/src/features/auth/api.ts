import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useAuthStore } from "@/lib/authStore";
import type { Me, TokenPair } from "@/lib/types";

export function useMe() {
  const token = useAuthStore((s) => s.accessToken);
  return useQuery({ queryKey: ["me"], queryFn: () => api<Me>("/me"), enabled: !!token, staleTime: 60_000 });
}

function useTokenMutation<V>(path: string) {
  const setTokens = useAuthStore((s) => s.setTokens);
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: V) => api<TokenPair>(path, { method: "POST", body }),
    onSuccess: (t) => {
      setTokens(t.access_token, t.refresh_token);
      qc.invalidateQueries();
    },
  });
}

export const useLogin = () => useTokenMutation<{ email: string; password: string }>("/auth/login");
export const useSignup = () =>
  useTokenMutation<{ email: string; password: string; nickname: string; birth_year?: number | null }>(
    "/auth/signup",
  );

export function useLogout() {
  const logout = useAuthStore((s) => s.logout);
  const qc = useQueryClient();
  return () => {
    logout();
    qc.clear();
  };
}
