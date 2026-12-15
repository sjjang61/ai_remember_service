import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, authFetch, toApiError } from "@/lib/api";
import type {
  DeletionRead,
  FarewellRead,
  MemberRead,
  SpaceCreate,
  SpaceRead,
  SpaceUpdate,
} from "@/lib/types";

export const spaceKeys = {
  all: ["spaces"] as const,
  one: (id: number) => ["spaces", id] as const,
  members: (id: number) => ["spaces", id, "members"] as const,
  farewell: (id: number) => ["spaces", id, "farewell"] as const,
};

export const useSpaces = () => useQuery({ queryKey: spaceKeys.all, queryFn: () => api<SpaceRead[]>("/spaces") });

export const useSpace = (id: number) =>
  useQuery({ queryKey: spaceKeys.one(id), queryFn: () => api<SpaceRead>(`/spaces/${id}`), enabled: id > 0 });

export function useCreateSpace() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: SpaceCreate) => api<SpaceRead>("/spaces", { method: "POST", body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: spaceKeys.all }),
  });
}

export function useUpdateSpace(id: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: SpaceUpdate) => api<SpaceRead>(`/spaces/${id}`, { method: "PATCH", body }),
    onSuccess: (s) => {
      qc.setQueryData(spaceKeys.one(id), s);
      qc.invalidateQueries({ queryKey: spaceKeys.all });
    },
  });
}

export function useDeleteSpace(id: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api<DeletionRead>(`/spaces/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: spaceKeys.all }),
  });
}

export const useMembers = (id: number) =>
  useQuery({ queryKey: spaceKeys.members(id), queryFn: () => api<MemberRead[]>(`/spaces/${id}/members`) });

export function useInviteMember(id: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { email: string; role: "editor" | "viewer" }) =>
      api<MemberRead>(`/spaces/${id}/members`, { method: "POST", body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: spaceKeys.members(id) }),
  });
}

/** 프로필 사진: presign → PUT → PATCH profile_image_key */
export function useUploadProfileImage(id: number) {
  const update = useUpdateSpace(id);
  return useMutation({
    mutationFn: async (file: File) => {
      const p = await api<{ upload_url: string; key: string; headers: Record<string, string> }>(
        `/spaces/${id}/profile-image/presign`,
        { method: "POST", body: { filename: file.name, content_type: file.type || "image/jpeg" } },
      );
      const put = await fetch(p.upload_url, { method: "PUT", headers: p.headers, body: file });
      if (!put.ok) throw new Error("사진을 올리지 못했어요.");
      return update.mutateAsync({ profile_image_key: p.key });
    },
  });
}

export const useFarewellLetters = (id: number) =>
  useQuery({ queryKey: spaceKeys.farewell(id), queryFn: () => api<FarewellRead[]>(`/spaces/${id}/farewell`) });

export function useSaveFarewell(id: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { content: string; archive_space: boolean }) =>
      api<FarewellRead>(`/spaces/${id}/farewell`, { method: "POST", body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: spaceKeys.farewell(id) });
      qc.invalidateQueries({ queryKey: spaceKeys.one(id) });
      qc.invalidateQueries({ queryKey: spaceKeys.all });
    },
  });
}

/** 인증이 필요한 텍스트 다운로드 (대화 내보내기 등). */
export async function downloadText(path: string, filename: string): Promise<void> {
  const res = await authFetch(path);
  if (!res.ok) throw await toApiError(res);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}
