import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type {
  MapPin,
  MemoryEventDetail,
  MemoryEventRead,
  MemoryEventUpdate,
  PersonRead,
  PersonsUpdate,
  ThreadRead,
  TodayCardRead,
} from "@/lib/types";

export interface MemoryFilter {
  from?: string;
  to?: string;
  place?: string;
}

export const memoryKeys = {
  list: (sid: number, f: MemoryFilter = {}) => ["spaces", sid, "memories", f] as const,
  map: (sid: number) => ["spaces", sid, "memories", "map"] as const,
  detail: (sid: number, eid: number) => ["spaces", sid, "memories", "detail", eid] as const,
  persons: (sid: number) => ["spaces", sid, "persons"] as const,
  today: (sid: number, limit: number) => ["spaces", sid, "memories", "today", limit] as const,
  thread: (sid: number, tid: number) => ["spaces", sid, "threads", tid] as const,
};

/** 홈 "오늘의 기억 카드" — 하루 동안 같은 카드가 나오므로 오래 캐시해도 된다 (사진 URL 만료 5분 고려). */
export const useTodayCards = (sid: number, limit = 3) =>
  useQuery({
    queryKey: memoryKeys.today(sid, limit),
    queryFn: () => api<TodayCardRead[]>(`/spaces/${sid}/memories/today?limit=${limit}`),
    staleTime: 4 * 60_000,
  });

export const useThread = (sid: number, tid: number | null) =>
  useQuery({
    queryKey: memoryKeys.thread(sid, tid ?? 0),
    queryFn: () => api<ThreadRead>(`/spaces/${sid}/threads/${tid}`),
    enabled: !!tid,
  });

export function useMemories(sid: number, f: MemoryFilter = {}) {
  const qs = new URLSearchParams(Object.entries(f).filter(([, v]) => !!v) as [string, string][]).toString();
  return useQuery({
    queryKey: memoryKeys.list(sid, f),
    queryFn: () => api<MemoryEventRead[]>(`/spaces/${sid}/memories${qs ? `?${qs}` : ""}`),
  });
}

export const useMemoryMap = (sid: number) =>
  useQuery({ queryKey: memoryKeys.map(sid), queryFn: () => api<MapPin[]>(`/spaces/${sid}/memories/map`) });

export const useMemoryEvent = (sid: number, eid: number) =>
  useQuery({
    queryKey: memoryKeys.detail(sid, eid),
    queryFn: () => api<MemoryEventDetail>(`/spaces/${sid}/memories/${eid}`),
    enabled: eid > 0,
  });

export function useUpdateMemoryEvent(sid: number, eid: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: MemoryEventUpdate) =>
      api<MemoryEventDetail>(`/spaces/${sid}/memories/${eid}`, { method: "PATCH", body }),
    onSuccess: (d) => {
      qc.setQueryData(memoryKeys.detail(sid, eid), d);
      qc.invalidateQueries({ queryKey: ["spaces", sid, "memories"] });
    },
  });
}

export const usePersons = (sid: number) =>
  useQuery({ queryKey: memoryKeys.persons(sid), queryFn: () => api<PersonRead[]>(`/spaces/${sid}/persons`) });

export function useSavePersons(sid: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: PersonsUpdate) => api<PersonRead[]>(`/spaces/${sid}/persons`, { method: "PUT", body }),
    onSuccess: (p) => qc.setQueryData(memoryKeys.persons(sid), p),
  });
}
