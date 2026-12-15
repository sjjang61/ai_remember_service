import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { ChatMode, ChatSessionRead, ChatTurnRead } from "@/lib/types";

export const chatKeys = {
  sessions: (sid: number) => ["spaces", sid, "chat", "sessions"] as const,
  turns: (sessionId: number) => ["chat", sessionId, "turns"] as const,
};

export const useChatSessions = (sid: number) =>
  useQuery({
    queryKey: chatKeys.sessions(sid),
    queryFn: () => api<ChatSessionRead[]>(`/spaces/${sid}/chat/sessions`),
  });

export function useStartChat(sid: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { mode: ChatMode; event_id?: number | null }) =>
      api<ChatSessionRead>(`/spaces/${sid}/chat/sessions`, { method: "POST", body }),
    onSuccess: (s) => {
      qc.invalidateQueries({ queryKey: chatKeys.sessions(sid) });
      if (s.opening_turn) qc.setQueryData(chatKeys.turns(s.id), [s.opening_turn]);
    },
  });
}

export const useChatTurns = (sessionId: number) =>
  useQuery({
    queryKey: chatKeys.turns(sessionId),
    queryFn: () => api<ChatTurnRead[]>(`/chat/sessions/${sessionId}/messages`),
    enabled: sessionId > 0,
    staleTime: Infinity,
  });

export function useEndChat(sessionId: number) {
  return useMutation({ mutationFn: () => api<unknown>(`/chat/sessions/${sessionId}/end`, { method: "POST" }) });
}

export function useFeedback() {
  return useMutation({
    mutationFn: ({ turnId, value }: { turnId: number; value: "like" | "awkward" }) =>
      api<unknown>(`/chat/turns/${turnId}/feedback`, { method: "POST", body: { value } }),
  });
}
