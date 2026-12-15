import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Alert, EmptyState, Spinner } from "@/components/ui/feedback";
import { useSpaceId } from "@/app/SpaceLayout";
import { useParticipants, useSaveParticipants } from "@/features/upload/api";
import { errorMessage } from "@/lib/api";

type Role = "deceased" | "user" | "other";
const ROLES: { value: Role; label: string }[] = [
  { value: "deceased", label: "그분" },
  { value: "user", label: "나" },
  { value: "other", label: "기타(제외)" },
];

export function ParticipantsPage() {
  const sid = useSpaceId();
  const [params] = useSearchParams();
  const uploadId = Number(params.get("upload_id")) || undefined;
  const { data, isLoading, error } = useParticipants(sid, uploadId);
  const save = useSaveParticipants(sid);
  const nav = useNavigate();
  const [roles, setRoles] = useState<Record<number, Role>>({});

  useEffect(() => {
    if (data) setRoles(Object.fromEntries(data.map((p) => [p.id, (p.mapped_role ?? "other") as Role])));
  }, [data]);

  const targetUpload = uploadId ?? data?.[0]?.upload_id;
  const list = useMemo(() => (data ?? []).filter((p) => p.upload_id === targetUpload), [data, targetUpload]);
  const deceased = list.filter((p) => roles[p.id] === "deceased").length;
  const users = list.filter((p) => roles[p.id] === "user").length;
  const valid = deceased === 1 && users >= 1;

  if (isLoading) return <Spinner />;
  if (error) return <Alert tone="warning">{errorMessage(error)}</Alert>;
  if (!list.length || !targetUpload) return <EmptyState title="선택할 대화 참여자가 없어요" />;

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-semibold">대화 속 이름 확인</h2>
        <p className="text-warm-600">
          누가 그분이고 누가 나인지 알려 주세요. '기타'로 고른 분들의 메시지는 저장하거나 분석하지 않아요.
        </p>
      </div>
      <ul className="space-y-3">
        {list.map((p) => (
          <li key={p.id}>
            <Card>
              <fieldset>
                <legend className="text-lg font-semibold">
                  {p.raw_name} <span className="text-sm font-normal text-warm-500">메시지 {p.message_count.toLocaleString()}개</span>
                </legend>
                {p.preview.length > 0 && (
                  <ul className="mt-2 space-y-1 rounded-2xl bg-cream-100 p-3 text-sm text-warm-700">
                    {p.preview.slice(0, 3).map((line, i) => (
                      <li key={i} className="truncate">
                        {line}
                      </li>
                    ))}
                  </ul>
                )}
                <div className="mt-3 flex flex-wrap gap-2">
                  {ROLES.map((r) => (
                    <label
                      key={r.value}
                      className={`cursor-pointer rounded-full border px-4 py-2 ${roles[p.id] === r.value ? "border-rose-400 bg-rose-50 font-medium" : "border-warm-300 bg-cream-50"}`}
                    >
                      <input
                        type="radio"
                        className="sr-only"
                        name={`role-${p.id}`}
                        value={r.value}
                        checked={roles[p.id] === r.value}
                        onChange={() => setRoles((s) => ({ ...s, [p.id]: r.value }))}
                      />
                      {r.label}
                    </label>
                  ))}
                </div>
              </fieldset>
            </Card>
          </li>
        ))}
      </ul>
      {!valid && (
        <Alert tone="info">
          '그분'은 한 명, '나'는 한 명 이상 골라 주세요. (지금 그분 {deceased}명, 나 {users}명)
          {deceased > 1 && " 같은 분이 여러 이름으로 보이면 메시지가 가장 많은 이름 하나만 '그분'으로 두고 나머지는 '기타'로 골라 주세요."}
        </Alert>
      )}
      {save.error && <Alert tone="warning">{errorMessage(save.error)}</Alert>}
      <Button
        disabled={!valid || save.isPending}
        onClick={async () => {
          await save.mutateAsync({
            upload_id: targetUpload,
            mappings: list.map((p) => ({ participant_id: p.id, mapped_role: roles[p.id] ?? "other" })),
          });
          nav(`/spaces/${sid}/upload`);
        }}
      >
        저장하고 분석 시작
      </Button>
    </div>
  );
}
