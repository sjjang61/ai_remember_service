import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Alert } from "@/components/ui/feedback";
import { FieldError, Input, Label } from "@/components/ui/input";
import { useCreateSpace } from "@/features/space/api";
import { errorMessage } from "@/lib/api";

const mustAgree = z.boolean().refine((v) => v, { message: "동의가 필요해요." });

const schema = z
  .object({
    deceased_name: z.string().trim().min(1, "이름을 입력해 주세요.").max(50),
    deceased_nickname: z.string().max(50).optional(),
    birth_date: z.string().optional(),
    death_date: z.string().optional(),
    relation: z.string().trim().min(1, "관계를 입력해 주세요.").max(30),
    how_deceased_called_user: z.string().max(50).optional(),
    own_records_only: mustAgree,
    relation_confirmed: mustAgree,
    no_known_refusal: mustAgree,
    understands_ai: mustAgree,
  })
  .refine((v) => !v.birth_date || !v.death_date || v.birth_date <= v.death_date, {
    path: ["death_date"],
    message: "생년월일이 떠나신 날보다 늦을 수 없어요.",
  });
type Values = z.infer<typeof schema>;

const STEPS = ["그분에 대해", "관계와 호칭", "동의"] as const;
const STEP_FIELDS: (keyof Values)[][] = [
  ["deceased_name", "deceased_nickname", "birth_date", "death_date"],
  ["relation", "how_deceased_called_user"],
  ["own_records_only", "relation_confirmed", "no_known_refusal", "understands_ai"],
];

const CONSENTS: { key: keyof Values; label: string }[] = [
  { key: "own_records_only", label: "제가 직접 주고받은 대화와 사진만 올리겠습니다." },
  { key: "relation_confirmed", label: "그분과의 관계 및 자료를 사용할 권한이 있음을 확인합니다." },
  {
    key: "no_known_refusal",
    label: "그분이 생전에 이런 이용을 원하지 않는다는 뜻(유언, 가족 합의 등)을 남기지 않았음을 확인합니다.",
  },
  { key: "understands_ai", label: "대화는 기록을 바탕으로 AI가 재구성한 것이며, 실제 그분이 아님을 이해합니다." },
];

export function SpaceNewPage() {
  const [step, setStep] = useState(0);
  const nav = useNavigate();
  const create = useCreateSpace();
  const { register, handleSubmit, trigger, formState } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { own_records_only: false, relation_confirmed: false, no_known_refusal: false, understands_ai: false },
  });
  const e = formState.errors;

  async function next() {
    if (await trigger(STEP_FIELDS[step])) setStep((s) => s + 1);
  }

  const onSubmit = handleSubmit(async (v) => {
    const s = await create.mutateAsync({
      deceased_name: v.deceased_name,
      deceased_nickname: v.deceased_nickname || null,
      relation: v.relation,
      how_deceased_called_user: v.how_deceased_called_user || null,
      birth_date: v.birth_date || null,
      death_date: v.death_date || null,
      consent: {
        own_records_only: v.own_records_only,
        relation_confirmed: v.relation_confirmed,
        no_known_refusal: v.no_known_refusal,
        understands_ai: v.understands_ai,
      },
    });
    nav(`/spaces/${s.id}/upload`);
  });

  return (
    <Card className="mx-auto max-w-xl">
      <h1 className="text-2xl font-semibold">새 메모리 공간</h1>
      <ol className="mt-4 flex gap-2" aria-label="진행 단계">
        {STEPS.map((label, i) => (
          <li
            key={label}
            aria-current={i === step ? "step" : undefined}
            className={`flex-1 rounded-full px-3 py-1 text-center text-sm ${i === step ? "bg-rose-600 text-white" : i < step ? "bg-sage-100 text-sage-700" : "bg-cream-200 text-warm-500"}`}
          >
            {i + 1}. {label}
          </li>
        ))}
      </ol>
      <form className="mt-6 space-y-4" onSubmit={onSubmit} noValidate>
        {step === 0 && (
          <>
            <div>
              <Label htmlFor="deceased_name">이름</Label>
              <Input id="deceased_name" {...register("deceased_name")} />
              <FieldError message={e.deceased_name?.message} />
            </div>
            <div>
              <Label htmlFor="deceased_nickname">내가 부르던 호칭 (선택)</Label>
              <Input id="deceased_nickname" placeholder="예: 엄마, 할머니, 여보" {...register("deceased_nickname")} />
              <p className="mt-1 text-sm text-warm-500">화면에서는 이 호칭으로 그분을 불러 드려요.</p>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <Label htmlFor="birth_date">태어나신 날 (선택)</Label>
                <Input id="birth_date" type="date" {...register("birth_date")} />
              </div>
              <div>
                <Label htmlFor="death_date">떠나신 날 (선택)</Label>
                <Input id="death_date" type="date" {...register("death_date")} />
                <FieldError message={e.death_date?.message} />
              </div>
            </div>
          </>
        )}
        {step === 1 && (
          <>
            <div>
              <Label htmlFor="relation">나와의 관계</Label>
              <Input id="relation" placeholder="예: 어머니, 배우자, 친구" {...register("relation")} />
              <FieldError message={e.relation?.message} />
            </div>
            <div>
              <Label htmlFor="how_deceased_called_user">그분이 나를 부르던 호칭 (선택)</Label>
              <Input id="how_deceased_called_user" placeholder="예: 우리 딸, 여보, 민지야" {...register("how_deceased_called_user")} />
            </div>
          </>
        )}
        {step === 2 && (
          <fieldset className="space-y-3">
            <legend className="mb-2 text-warm-700">
              소중한 기록을 함께 다루기 위해 아래 내용을 확인해 주세요. 그분이 생전에 원하지 않으셨다면 이 서비스를 이용하실
              수 없어요.
            </legend>
            {CONSENTS.map((c) => (
              <div key={c.key}>
                <label className="flex items-start gap-3 rounded-2xl border border-cream-200 p-3">
                  <input type="checkbox" className="mt-1 h-5 w-5 accent-rose-600" {...register(c.key)} />
                  <span>{c.label}</span>
                </label>
                <FieldError message={e[c.key]?.message} />
              </div>
            ))}
          </fieldset>
        )}
        {create.error && <Alert tone="warning">{errorMessage(create.error)}</Alert>}
        <div className="flex justify-between pt-2">
          <Button variant="ghost" disabled={step === 0} onClick={() => setStep((s) => s - 1)}>
            이전
          </Button>
          {step < STEPS.length - 1 ? (
            <Button onClick={next}>다음</Button>
          ) : (
            <Button type="submit" disabled={formState.isSubmitting}>
              공간 만들기
            </Button>
          )}
        </div>
      </form>
    </Card>
  );
}
