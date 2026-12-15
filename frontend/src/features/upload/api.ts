import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type {
  AnalysisRead,
  ParticipantRead,
  ParticipantsUpdate,
  PresignRead,
  UploadKind,
  UploadRead,
} from "@/lib/types";

export const uploadKeys = {
  list: (sid: number) => ["spaces", sid, "uploads"] as const,
  analysis: (sid: number) => ["spaces", sid, "analysis"] as const,
  participants: (sid: number, uid?: number) => ["spaces", sid, "participants", uid ?? "all"] as const,
};

const ACTIVE = new Set(["pending", "processing"]);

export const useUploads = (sid: number) =>
  useQuery({
    queryKey: uploadKeys.list(sid),
    queryFn: () => api<UploadRead[]>(`/spaces/${sid}/uploads`),
    // 분석 진행 중이면 3초마다 진행률 갱신
    refetchInterval: (q) => (q.state.data?.some((u) => ACTIVE.has(u.status)) ? 3000 : false),
  });

export const useAnalysis = (sid: number) =>
  useQuery({
    queryKey: uploadKeys.analysis(sid),
    queryFn: () => api<AnalysisRead>(`/spaces/${sid}/analysis`),
    refetchInterval: (q) => (q.state.data?.uploads.some((u) => ACTIVE.has(u.status)) ? 4000 : false),
  });

export function kindForFile(file: File): UploadKind | null {
  const name = file.name.toLowerCase();
  if (/\.(txt|csv|xml)$/.test(name)) return "chat";
  if (/\.(jpe?g|png|heic|heif|webp)$/.test(name)) return "photo";
  if (name.endsWith(".zip")) return "zip";
  return null;
}

/** 브라우저에서 전송 중인 업로드 — 취소 시 전송을 중단하기 위해 upload_id 별로 보관 */
const inflight = new Map<number, AbortController>();

/** 사용자가 취소해 중단된 업로드 (오류 목록에 표시하지 않는다) */
export class UploadCancelledError extends Error {
  constructor(filename: string) {
    super(`${filename} 업로드를 취소했어요.`);
    this.name = "UploadCancelledError";
  }
}

/** presign → 객체 스토리지 PUT → complete (분석 시작) */
export function useUploadFile(sid: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ file, kind }: { file: File; kind: UploadKind }) => {
      const p = await api<PresignRead>(`/spaces/${sid}/uploads/presign`, {
        method: "POST",
        body: {
          kind,
          filename: file.name,
          content_type: file.type || "application/octet-stream",
          size_bytes: file.size,
        },
      });
      // 목록에 '대기 중'으로 바로 보여 전송 중에도 취소할 수 있게 한다
      qc.invalidateQueries({ queryKey: uploadKeys.list(sid) });
      const ctrl = new AbortController();
      inflight.set(p.upload_id, ctrl);
      try {
        const put = await fetch(p.upload_url, {
          method: p.method || "PUT",
          headers: p.headers,
          body: file,
          signal: ctrl.signal,
        });
        if (!put.ok) throw new Error(`${file.name} 업로드에 실패했어요.`);
      } catch (err) {
        if (ctrl.signal.aborted) throw new UploadCancelledError(file.name);
        throw err;
      } finally {
        inflight.delete(p.upload_id);
      }
      return api<UploadRead>(`/spaces/${sid}/uploads/${p.upload_id}/complete`, { method: "POST" });
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: uploadKeys.list(sid) });
      qc.invalidateQueries({ queryKey: uploadKeys.analysis(sid) });
    },
  });
}

/** 대기 중·실패한 업로드 취소 — 전송 중이면 전송도 중단한다 */
export function useCancelUpload(sid: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (uploadId: number) => {
      inflight.get(uploadId)?.abort();
      await api<void>(`/spaces/${sid}/uploads/${uploadId}`, { method: "DELETE" });
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: uploadKeys.list(sid) });
      qc.invalidateQueries({ queryKey: uploadKeys.analysis(sid) });
    },
  });
}

/** 실패한 업로드 다시 분석 — 이미 올라간 원본으로 complete 를 다시 호출한다 */
export function useRetryUpload(sid: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (uploadId: number) =>
      api<UploadRead>(`/spaces/${sid}/uploads/${uploadId}/complete`, { method: "POST" }),
    onSettled: () => {
      qc.invalidateQueries({ queryKey: uploadKeys.list(sid) });
      qc.invalidateQueries({ queryKey: uploadKeys.analysis(sid) });
    },
  });
}

export const useParticipants = (sid: number, uploadId?: number) =>
  useQuery({
    queryKey: uploadKeys.participants(sid, uploadId),
    queryFn: () =>
      api<ParticipantRead[]>(`/spaces/${sid}/participants${uploadId ? `?upload_id=${uploadId}` : ""}`),
  });

export function useSaveParticipants(sid: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: ParticipantsUpdate) =>
      api<ParticipantRead[]>(`/spaces/${sid}/participants`, { method: "PUT", body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["spaces", sid] });
    },
  });
}
