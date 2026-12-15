import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { PersonaRead, PersonaUpdate } from "@/lib/types";

const key = (sid: number) => ["spaces", sid, "persona"] as const;

export const usePersona = (sid: number) =>
  useQuery({ queryKey: key(sid), queryFn: () => api<PersonaRead>(`/spaces/${sid}/persona`), retry: false });

export function useUpdatePersona(sid: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: PersonaUpdate) => api<PersonaRead>(`/spaces/${sid}/persona`, { method: "PATCH", body }),
    onSuccess: (p) => qc.setQueryData(key(sid), p),
  });
}

export function useReanalyze(sid: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api<unknown>(`/spaces/${sid}/persona/reanalyze`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["spaces", sid] }),
  });
}
