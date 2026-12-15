import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Alert } from "@/components/ui/feedback";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label, Select } from "@/components/ui/input";
import { errorMessage } from "@/lib/api";
import { displayName } from "@/lib/format";
import type { LLMProviderName, SpaceRead } from "@/lib/types";
import { useDeleteSpace, useInviteMember, useMembers, useUpdateSpace, useUploadProfileImage } from "./api";

const ROLE_LABEL: Record<string, string> = { owner: "관리자", editor: "함께 관리", viewer: "보기만" };

export function SpaceManageCard({ space }: { space: SpaceRead }) {
  const isOwner = space.my_role === "owner";
  const { data: members } = useMembers(space.id);
  const invite = useInviteMember(space.id);
  const update = useUpdateSpace(space.id);
  const del = useDeleteSpace(space.id);
  const photo = useUploadProfileImage(space.id);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<"editor" | "viewer">("viewer");
  const [confirm, setConfirm] = useState(false);
  const [typed, setTyped] = useState("");
  const name = displayName(space);

  return (
    <Card>
      <CardTitle>{name}</CardTitle>
      {space.pending_deletion_requests > 0 && isOwner && (
        <Alert tone="warning" className="mt-3">
          다른 가족이 이 공간의 삭제를 요청했어요 ({space.pending_deletion_requests}건). 함께 이야기 나눈 뒤 결정해 주세요.
        </Alert>
      )}
      <div className="mt-4 space-y-4">
        {space.my_role !== "viewer" && (
          <div>
            <Label htmlFor={`photo-${space.id}`}>프로필 사진</Label>
            <input
              id={`photo-${space.id}`}
              type="file"
              accept="image/*"
              onChange={(e) => e.target.files?.[0] && photo.mutate(e.target.files[0])}
            />
            {photo.error && <p className="text-sm text-care-700">{errorMessage(photo.error)}</p>}
          </div>
        )}
        <div>
          <p className="font-medium text-warm-700">함께하는 가족</p>
          <ul className="mt-1 text-warm-700">
            {members?.map((m) => (
              <li key={m.user_id}>
                {m.nickname} · {ROLE_LABEL[m.role] ?? m.role}
              </li>
            ))}
          </ul>
          {isOwner && (
            <form
              className="mt-2 flex flex-wrap gap-2"
              onSubmit={async (e) => {
                e.preventDefault();
                await invite.mutateAsync({ email, role });
                setEmail("");
              }}
            >
              <Input
                aria-label="초대할 가족 이메일"
                type="email"
                required
                placeholder="가입한 가족의 이메일"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="min-w-0 flex-1"
              />
              <Select aria-label="권한" value={role} onChange={(e) => setRole(e.target.value as "editor" | "viewer")} className="w-32">
                <option value="viewer">보기만</option>
                <option value="editor">함께 관리</option>
              </Select>
              <Button type="submit" variant="outline" disabled={invite.isPending}>
                초대
              </Button>
            </form>
          )}
          {invite.error && <p className="mt-1 text-sm text-care-700">{errorMessage(invite.error)}</p>}
        </div>
        {isOwner && (
          <div>
            <Label htmlFor={`llm-${space.id}`}>대화에 사용할 AI</Label>
            <Select
              id={`llm-${space.id}`}
              value={space.llm_provider_override ?? ""}
              onChange={(e) => update.mutate({ llm_provider_override: (e.target.value || null) as LLMProviderName | null })}
            >
              <option value="">기본 설정 사용</option>
              <option value="claude">Claude</option>
              <option value="openai">GPT</option>
              <option value="gemini">Gemini</option>
            </Select>
            <p className="mt-1 text-sm text-warm-500">AI를 바꾸면 말투가 조금 달라질 수 있어요.</p>
          </div>
        )}
        {isOwner && (
          <div>
            <p className="font-medium text-warm-700">대화에 함께 보여 줄 사진</p>
            <p className="mt-1 text-sm text-warm-500">
              대화와 어울리는 사진은 서비스 안에서만 사진 내용을 살펴 골라요. 사진은 밖으로 나가지 않아요.
            </p>
            <label className="mt-3 flex items-start gap-3">
              <input
                type="checkbox"
                className="mt-0.5 h-5 w-5 shrink-0 accent-rose-600"
                checked={!!space.photo_caption_opt_in}
                disabled={update.isPending}
                onChange={(e) => update.mutate({ photo_caption_opt_in: e.target.checked })}
                aria-describedby={`caption-help-${space.id}`}
              />
              <span>
                <span className="text-warm-700">외부 AI로 사진 장면 설명 만들기 (선택)</span>
                <span id={`caption-help-${space.id}`} className="mt-1 block text-sm text-warm-500">
                  바다, 음식, 꽃처럼 사진 속 장면을 글로 정리해 두면 대화가 사진과 더 잘 이어져요. 위치 정보를 지운 작은 사진만
                  외부 AI로 보내고, AI 학습에는 쓰이지 않아요. 사진 속 사람이 누구인지는 분석하지 않아요. 끄면 만든 설명은 모두
                  지워져요.
                </span>
              </span>
            </label>
            {update.error && <p className="mt-1 text-sm text-care-700">{errorMessage(update.error)}</p>}
          </div>
        )}
        <div className="border-t border-cream-200 pt-4">
          <Button variant="danger" size="sm" onClick={() => setConfirm(true)}>
            {isOwner ? "공간과 모든 자료 삭제" : "삭제 요청하기"}
          </Button>
          {del.data && (
            <Alert tone="info" className="mt-3">
              {del.data.message}
            </Alert>
          )}
        </div>
      </div>
      <Dialog open={confirm} onClose={() => setConfirm(false)} title={isOwner ? "정말 삭제할까요?" : "삭제를 요청할까요?"}>
        {isOwner ? (
          <>
            <p>
              올린 대화와 사진, 분석 결과, 대화 기록이 모두 지워지고 되돌릴 수 없어요. 백업을 포함해 30일 이내에 완전히
              파기됩니다.
            </p>
            <Label htmlFor="confirm-name" className="mt-4">
              확인을 위해 '{name}'을(를) 입력해 주세요
            </Label>
            <Input id="confirm-name" value={typed} onChange={(e) => setTyped(e.target.value)} />
          </>
        ) : (
          <p>공간 관리자에게 삭제 요청이 전달돼요.</p>
        )}
        {del.error && <Alert tone="warning" className="mt-3">{errorMessage(del.error)}</Alert>}
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setConfirm(false)}>
            취소
          </Button>
          <Button
            variant="danger"
            disabled={(isOwner && typed !== name) || del.isPending}
            onClick={async () => {
              await del.mutateAsync();
              setConfirm(false);
            }}
          >
            {isOwner ? "삭제" : "요청"}
          </Button>
        </div>
      </Dialog>
    </Card>
  );
}
