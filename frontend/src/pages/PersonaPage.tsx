import { useEffect, useState } from "react";
import { useOutletContext } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Alert, Badge, EmptyState, Spinner } from "@/components/ui/feedback";
import { Input, Label, Textarea } from "@/components/ui/input";
import { useSpaceId } from "@/app/SpaceLayout";
import { usePersona, useReanalyze, useUpdatePersona } from "@/features/persona/api";
import { useUpdateSpace } from "@/features/space/api";
import { ApiError, errorMessage } from "@/lib/api";
import { displayName } from "@/lib/format";
import type { PersonaUpdate, SpaceRead } from "@/lib/types";

const list = (v: unknown): string[] => (Array.isArray(v) ? v.map(String) : []);
const str = (v: unknown): string => (typeof v === "string" ? v : "");
const splitList = (s: string) =>
  s
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);

function StatChips({ title, values }: { title: string; values: string[] }) {
  if (!values.length) return null;
  return (
    <div>
      <p className="text-sm text-warm-500">{title}</p>
      <div className="mt-1 flex flex-wrap gap-1.5">
        {values.map((v) => (
          <Badge key={v}>{v}</Badge>
        ))}
      </div>
    </div>
  );
}

export function PersonaPage() {
  const sid = useSpaceId();
  const space = useOutletContext<SpaceRead>();
  const { data, isLoading, error } = usePersona(sid);
  const update = useUpdatePersona(sid);
  const reanalyze = useReanalyze(sid);
  const updateSpace = useUpdateSpace(sid);
  const canEdit = space.my_role !== "viewer" && space.status !== "archived";
  const [form, setForm] = useState({
    how_calls_user: "",
    self_reference: "",
    speech_style: "",
    personality: "",
    catchphrases: "",
    emoji: "",
    laugh_style: "",
    interests: "",
    affection_expression: "",
    notes: "",
  });
  const [forbidden, setForbidden] = useState(space.forbidden_topics.join(", "));
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (!data) return;
    const e = data.effective;
    setForm({
      how_calls_user: list(e.how_calls_user).join(", "),
      self_reference: list(e.self_reference).join(", "),
      speech_style: str(e.speech_style),
      personality: str(e.personality),
      catchphrases: list(e.catchphrases).join(", "),
      emoji: list(e.emoji).join(" "),
      laugh_style: str(e.laugh_style),
      interests: list(e.interests).join(", "),
      affection_expression: str(e.affection_expression),
      notes: str(e.notes),
    });
  }, [data]);

  if (isLoading) return <Spinner />;
  if (error instanceof ApiError && error.status === 404)
    return <EmptyState title="아직 말투 분석 결과가 없어요">대화 기록을 올리고 화자를 선택하면 분석이 시작돼요.</EmptyState>;
  if (error || !data) return <Alert tone="warning">{errorMessage(error)}</Alert>;

  const stats = data.stats as Record<string, unknown>;
  const name = displayName(space);

  async function onSave() {
    const body: PersonaUpdate = {
      how_calls_user: splitList(form.how_calls_user),
      self_reference: splitList(form.self_reference),
      speech_style: form.speech_style,
      personality: form.personality,
      catchphrases: splitList(form.catchphrases),
      emoji: form.emoji.split(/\s+/).filter(Boolean),
      laugh_style: form.laugh_style,
      interests: splitList(form.interests),
      affection_expression: form.affection_expression,
      notes: form.notes,
    };
    await update.mutateAsync(body);
    await updateSpace.mutateAsync({ forbidden_topics: splitList(forbidden) });
    setSaved(true);
  }

  const field = (key: keyof typeof form, label: string, multiline = false, hint?: string) => (
    <div>
      <Label htmlFor={key}>{label}</Label>
      {multiline ? (
        <Textarea id={key} value={form[key]} disabled={!canEdit} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
      ) : (
        <Input id={key} value={form[key]} disabled={!canEdit} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
      )}
      {hint && <p className="mt-1 text-sm text-warm-500">{hint}</p>}
    </div>
  );

  return (
    <div className="space-y-6">
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle>{name}님의 말투</CardTitle>
          <span className="text-sm text-warm-500">분석 버전 {data.version}</span>
        </div>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          <StatChips title="나를 부르던 말" values={list(data.effective.how_calls_user)} />
          <StatChips title="자주 쓰던 말" values={list(data.effective.catchphrases).slice(0, 10)} />
          <StatChips title="자주 쓰던 이모지" values={list(data.effective.emoji)} />
          <StatChips title="자주 쓰던 어미" values={Object.keys((stats.ending_distribution as Record<string, number> | undefined) ?? {}).slice(0, 8)} />
          {typeof stats.banmal_ratio === "number" && (
            <p className="text-warm-700">반말 비율 {Math.round((stats.banmal_ratio as number) * 100)}%</p>
          )}
          {typeof stats.avg_chars === "number" && (
            <p className="text-warm-700">메시지 평균 {Math.round(stats.avg_chars as number)}자</p>
          )}
        </div>
      </Card>

      <Card>
        <CardTitle>직접 다듬기</CardTitle>
        <p className="mt-1 text-warm-600">분석이 어색하다면 기억하시는 대로 고쳐 주세요. 대화에 바로 반영돼요.</p>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          {field("how_calls_user", "나를 부르던 호칭", false, "쉼표로 구분")}
          {field("self_reference", "스스로를 부르던 말", false, "예: 엄마가, 나는")}
          {field("catchphrases", "자주 하던 말", false, "쉼표로 구분")}
          {field("emoji", "자주 쓰던 이모지", false, "띄어쓰기로 구분")}
          {field("laugh_style", "웃음 표현", false, "예: ㅎㅎ, ^^")}
          {field("interests", "관심사", false, "쉼표로 구분")}
        </div>
        <div className="mt-4 space-y-4">
          {field("speech_style", "말투 설명", true)}
          {field("personality", "성격", true)}
          {field("affection_expression", "애정 표현 방식", true)}
          {field("notes", "그 밖에 기억해 주면 좋을 것", true)}
          <div>
            <Label htmlFor="forbidden">대화에서 꺼내지 않았으면 하는 주제</Label>
            <Input id="forbidden" value={forbidden} disabled={!canEdit} onChange={(e) => setForbidden(e.target.value)} />
            <p className="mt-1 text-sm text-warm-500">쉼표로 구분 (예: 병원, 사고)</p>
          </div>
        </div>
        {(update.error || updateSpace.error) && (
          <Alert tone="warning" className="mt-4">
            {errorMessage(update.error ?? updateSpace.error)}
          </Alert>
        )}
        {saved && !update.isPending && (
          <Alert tone="info" className="mt-4">
            저장했어요.
          </Alert>
        )}
        {canEdit && (
          <div className="mt-4 flex flex-wrap gap-2">
            <Button onClick={onSave} disabled={update.isPending}>
              저장
            </Button>
            <Button variant="outline" onClick={() => reanalyze.mutate()} disabled={reanalyze.isPending}>
              {reanalyze.isSuccess ? "다시 분석 요청됨" : "다시 분석하기"}
            </Button>
          </div>
        )}
      </Card>

      {data.examples.length > 0 && (
        <Card>
          <CardTitle>실제 대화 예시</CardTitle>
          <p className="mt-1 text-warm-600">말투를 흉내 낼 때 참고하는 실제 대화예요. 쓰고 싶지 않은 예시는 빼 주세요.</p>
          <ul className="mt-4 space-y-3">
            {data.examples.map((ex) => (
              <li key={ex.id} className="rounded-2xl bg-cream-100 p-3">
                <p className="text-sm text-warm-500">나: {ex.context_text}</p>
                <p className="mt-1">
                  {name}: {ex.response_text}
                </p>
                <div className="mt-1 flex items-center justify-between">
                  <Badge>{ex.situation_tag}</Badge>
                  {canEdit && (
                    <button
                      className="text-sm text-warm-500 underline"
                      onClick={() => update.mutate({ removed_example_ids: [ex.id] })}
                    >
                      이 예시 빼기
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
