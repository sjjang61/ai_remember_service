import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Alert, Spinner } from "@/components/ui/feedback";
import { Input, Select } from "@/components/ui/input";
import { errorMessage } from "@/lib/api";
import type { LLMSettingItem, LLMTaskName } from "@/lib/types";
import { useLLMSettings, useUpdateLLMSettings } from "./api";

const TASKS: { task: LLMTaskName; label: string }[] = [
  { task: "persona_chat", label: "페르소나 대화" },
  { task: "style_analysis", label: "말투 분석" },
  { task: "memory_summary", label: "추억 요약" },
  { task: "safety_check", label: "위기 신호 보조 판정" },
  { task: "embedding", label: "임베딩" },
];

/** (관리자) 전역 Task 라우팅 설정 (F-16) */
export function LLMSettingsPanel() {
  const { data, isLoading, error } = useLLMSettings(true);
  const save = useUpdateLLMSettings();
  const [rows, setRows] = useState<Record<string, { provider: string; model: string }>>({});

  useEffect(() => {
    if (!data) return;
    const next: Record<string, { provider: string; model: string }> = {};
    for (const t of TASKS) {
      const o = data.overrides.find((x) => x.scope === "global" && x.task === t.task);
      next[t.task] = { provider: o?.provider ?? "", model: o?.model ?? "" };
    }
    setRows(next);
  }, [data]);

  if (isLoading) return <Spinner />;
  if (error || !data) return <Alert tone="warning">{errorMessage(error)}</Alert>;

  return (
    <Card>
      <CardTitle>AI 제공자 설정 (관리자)</CardTitle>
      <p className="mt-1 text-sm text-warm-600">
        사용 가능: {data.available_providers.join(", ") || "없음"} · 기본: {data.default_provider} · 대체 순서:{" "}
        {data.fallback_order.join(" → ")}
      </p>
      <table className="mt-4 w-full text-left">
        <thead>
          <tr className="text-sm text-warm-500">
            <th className="py-1">작업</th>
            <th className="py-1">제공자</th>
            <th className="py-1">모델 (비우면 기본값)</th>
          </tr>
        </thead>
        <tbody>
          {TASKS.map((t) => (
            <tr key={t.task}>
              <td className="py-1 pr-2">{t.label}</td>
              <td className="py-1 pr-2">
                <Select
                  aria-label={`${t.label} 제공자`}
                  value={rows[t.task]?.provider ?? ""}
                  onChange={(e) => setRows({ ...rows, [t.task]: { ...rows[t.task], provider: e.target.value } })}
                >
                  <option value="">환경설정 값 ({data.env_routing[t.task] ?? data.default_provider})</option>
                  {data.available_providers
                    .filter((p) => !(t.task === "embedding" && p === "claude"))
                    .map((p) => (
                      <option key={p} value={p}>
                        {p}
                      </option>
                    ))}
                </Select>
              </td>
              <td className="py-1">
                <Input
                  aria-label={`${t.label} 모델`}
                  value={rows[t.task]?.model ?? ""}
                  onChange={(e) => setRows({ ...rows, [t.task]: { ...rows[t.task], model: e.target.value } })}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {save.error && <Alert tone="warning" className="mt-3">{errorMessage(save.error)}</Alert>}
      <Button
        className="mt-4"
        disabled={save.isPending}
        onClick={() => {
          const overrides: LLMSettingItem[] = [
            // 공간 단위 설정은 그대로 유지
            ...data.overrides.filter((o) => o.scope !== "global"),
            ...TASKS.filter((t) => rows[t.task]?.provider).map((t) => ({
              scope: "global" as const,
              scope_id: 0,
              task: t.task,
              provider: rows[t.task].provider as LLMSettingItem["provider"],
              model: rows[t.task].model || null,
              params: {},
            })),
          ];
          save.mutate(overrides);
        }}
      >
        저장
      </Button>
    </Card>
  );
}
